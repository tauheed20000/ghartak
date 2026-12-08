from datetime import date, timedelta
import json
from urllib.parse import urlencode

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .chatbot import get_reply
from .forms import BookingForm, CabSearchForm, EnquiryForm
from .models import Booking, ChatLog, Route, Testimonial, Vehicle
from .services import build_booking_whatsapp_url, calculate_fare, find_matching_route


def _default_trip_initial(query_params=None):
    """Build initial trip values from GET params with safe defaults."""
    params = query_params or {}
    default_date = (date.today() + timedelta(days=1)).isoformat()
    trip_type = params.get('trip_type') or 'outstation'
    valid_types = {choice[0] for choice in Booking.TRIP_TYPE_CHOICES}
    if trip_type not in valid_types:
        trip_type = 'outstation'

    trip_mode = params.get('trip_mode') or 'one_way'
    valid_modes = {choice[0] for choice in Booking.TRIP_MODE_CHOICES}
    if trip_mode not in valid_modes:
        trip_mode = 'one_way'

    return {
        'trip_type': trip_type,
        'trip_mode': trip_mode,
        'pickup': (params.get('pickup') or 'Maheshpati, Ujiarpur').strip(),
        'drop': (params.get('drop') or 'Patna Airport').strip(),
        'date': params.get('date') or default_date,
        'time': params.get('time') or '06:30',
    }


def home(request):
    """Render the GharTak homepage with fleet, routes, and approved testimonials from SQLite."""
    vehicles = Vehicle.objects.all()
    routes = Route.objects.filter(is_active=True)[:8]
    testimonials = Testimonial.objects.filter(is_approved=True)[:3]

    context = {
        'vehicles': vehicles,
        'routes': routes,
        'testimonials': testimonials,
        'star_range': range(1, 6),
        'default_pickup_date': (date.today() + timedelta(days=1)).isoformat(),
        'enquiry_form': EnquiryForm(),
    }
    return render(request, 'core/home.html', context)


def search_cabs(request):
    """Show available vehicles and estimated fares for the requested trip."""
    has_query = any(k in request.GET for k in ('pickup', 'drop', 'date', 'time', 'trip_type'))
    initial = _default_trip_initial(request.GET)

    if has_query:
        form = CabSearchForm(request.GET)
        if form.is_valid():
            trip = form.cleaned_data
        else:
            trip = {
                'trip_type': initial['trip_type'],
                'trip_mode': initial['trip_mode'],
                'pickup': initial['pickup'],
                'drop': initial['drop'],
                'date': date.today() + timedelta(days=1),
                'time': initial['time'],
            }
    else:
        form = CabSearchForm(initial=initial)
        trip = {
            'trip_type': initial['trip_type'],
            'trip_mode': initial['trip_mode'],
            'pickup': initial['pickup'],
            'drop': initial['drop'],
            'date': date.today() + timedelta(days=1),
            'time': initial['time'],
        }

    matched_route = find_matching_route(trip['pickup'], trip['drop'])
    available_vehicles = Vehicle.objects.filter(is_available=True)

    vehicle_results = []
    for vehicle in available_vehicles:
        effective_distance, estimated_fare = calculate_fare(
            matched_route,
            trip['trip_mode'],
            vehicle,
        )
        vehicle_results.append(
            {
                'vehicle': vehicle,
                'effective_distance': effective_distance,
                'estimated_fare': estimated_fare,
            }
        )

    raw_date = trip['date'].isoformat() if hasattr(trip['date'], 'isoformat') else str(trip['date'])
    raw_time = trip['time'].strftime('%H:%M') if hasattr(trip['time'], 'strftime') else str(trip['time'])
    trip_query = urlencode(
        {
            'trip_type': trip['trip_type'],
            'trip_mode': trip['trip_mode'],
            'pickup': trip['pickup'],
            'drop': trip['drop'],
            'date': raw_date,
            'time': raw_time,
        }
    )

    trip_type_label = dict(Booking.TRIP_TYPE_CHOICES).get(trip['trip_type'], 'Outstation')
    trip_mode_label = dict(Booking.TRIP_MODE_CHOICES).get(trip['trip_mode'], 'One Way')

    context = {
        'search_form': form,
        'trip': trip,
        'trip_date_str': raw_date,
        'trip_time_str': raw_time,
        'trip_type_label': trip_type_label,
        'trip_mode_label': trip_mode_label,
        'matched_route': matched_route,
        'vehicle_results': vehicle_results,
        'trip_query': trip_query,
        'has_query': has_query,
    }
    return render(request, 'core/search.html', context)


def book_cab(request, slug):
    """Display the booking form for a selected vehicle and save confirmed requests."""
    vehicle = get_object_or_404(Vehicle, slug=slug)
    if not vehicle.is_available:
        messages.warning(
            request,
            f'{vehicle.name} is coming soon! Please choose an available cab or send an enquiry.',
        )
        return redirect('core:search')

    if request.method == 'POST':
        form = BookingForm(request.POST)
        pickup_preview = request.POST.get('pickup', '').strip()
        drop_preview = request.POST.get('drop', '').strip()
        mode_preview = request.POST.get('trip_mode', 'one_way')

        if form.is_valid():
            booking = form.save(commit=False)
            booking.vehicle = vehicle
            matched_route = find_matching_route(booking.pickup, booking.drop)
            _, estimated_fare = calculate_fare(matched_route, booking.trip_mode, vehicle)
            booking.estimated_fare = estimated_fare
            booking.status = 'pending'
            booking.save()

            messages.success(
                request,
                f'Booking {booking.booking_code} received! Share it on WhatsApp for instant driver assignment.',
            )
            return redirect('core:booking_confirmation', booking_code=booking.booking_code)

        messages.error(request, 'Please fix the highlighted fields below to complete your booking.')
    else:
        initial = _default_trip_initial(request.GET)
        form = BookingForm(initial=initial)
        pickup_preview = initial['pickup']
        drop_preview = initial['drop']
        mode_preview = initial['trip_mode']

    matched_route = find_matching_route(pickup_preview, drop_preview)
    effective_distance, estimated_fare = calculate_fare(matched_route, mode_preview, vehicle)

    context = {
        'vehicle': vehicle,
        'form': form,
        'matched_route': matched_route,
        'effective_distance': effective_distance,
        'estimated_fare': estimated_fare,
    }
    return render(request, 'core/book.html', context)


def booking_confirmation(request, booking_code):
    """Show booking confirmation ID, trip summary, and pre-filled WhatsApp dispatch link."""
    booking = get_object_or_404(Booking.objects.select_related('vehicle'), booking_code=booking_code)
    whatsapp_url = build_booking_whatsapp_url(booking)

    context = {
        'booking': booking,
        'whatsapp_url': whatsapp_url,
    }
    return render(request, 'core/confirmation.html', context)


def submit_enquiry(request):
    """Handle general callback or custom trip enquiries with CSRF and phone validation."""
    if request.method == 'POST':
        form = EnquiryForm(request.POST)
        if form.is_valid():
            enquiry = form.save()
            messages.success(
                request,
                f'Thank you, {enquiry.name}! Our Samastipur desk will call you shortly on +91 {enquiry.phone}.',
            )
            next_url = request.POST.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            return redirect('core:enquiry')

        messages.error(request, 'Please check your name, 10-digit mobile number, and message.')
    else:
        form = EnquiryForm()

    return render(request, 'core/enquiry.html', {'form': form})


@require_POST
def chat_api(request):
    """JSON CSRF-protected endpoint for the GharTak Saathi chatbot."""
    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)

    user_message = str(payload.get('message', '')).strip()
    if len(user_message) > 500:
        return JsonResponse({'error': 'Message is too long (max 500 characters).'}, status=400)

    if not request.session.session_key:
        request.session.create()

    result = get_reply(user_message, request.session)

    if user_message and user_message != '__init__':
        ChatLog.objects.create(
            session_id=request.session.session_key,
            user_message=user_message,
            bot_reply=result['reply'],
            matched_intent=result.get('intent', ''),
        )

    result['timestamp'] = timezone.localtime().strftime('%I:%M %p')
    return JsonResponse(result)

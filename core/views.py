import json
from datetime import date, datetime, time, timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .chatbot import get_reply
from .forms import (
    AIRPORT_CHOICES,
    AIRPORT_COORDS,
    LOCAL_PACKAGE_CHOICES,
    SPECIAL_ASSIST_CHOICES,
    BookingForm,
    BookingSearchFlowForm,
    CabSearchForm,
    EnquiryForm,
    PassengerDetailsForm,
    TrackBookingForm,
)
from .maps import get_maps_provider
from .maps.places_catalog import DEFAULT_POPULAR_DROPS, DEFAULT_POPULAR_PICKUPS
from .models import Booking, ChatLog, FareSettings, LocalPackage, Route, Testimonial, Vehicle
from .notifications import notify_owner_email, notify_owner_whatsapp
from .pricing import calculate_booking_fare, get_default_pickup_datetime, recommend_vehicle
from .services import (
    build_booking_whatsapp_url,
    build_google_maps_route_url,
    calculate_fare,
    find_matching_route,
)
from .utils import rate_limit_ip


def _default_trip_initial(query_params=None):
    """Build initial trip values for legacy /search/ and /book/ GET routes."""
    params = query_params or {}
    default_date = (date.today() + timedelta(days=1)).isoformat()
    trip_type = params.get('trip_type') or 'outstation'
    if trip_type not in {c[0] for c in Booking.TRIP_TYPE_CHOICES}:
        trip_type = 'outstation'

    trip_mode = params.get('trip_mode') or 'one_way'
    if trip_mode not in {c[0] for c in Booking.TRIP_MODE_CHOICES}:
        trip_mode = 'one_way'

    return {
        'trip_type': trip_type,
        'trip_mode': trip_mode,
        'pickup': (params.get('pickup') or 'Maheshpati, Ujiarpur').strip(),
        'drop': (params.get('drop') or 'Patna Airport').strip(),
        'date': params.get('date') or default_date,
        'time': params.get('time') or '06:30',
    }


def _launch_greeting_state(request):
    """Return (is_active, force_replay) for the 30-second Launch Day Greeting burst."""
    force_replay = (request.GET.get('launch') or '').strip().lower() in ('1', 'true', 'yes')
    if force_replay:
        return True, True
    if not getattr(settings, 'LAUNCH_GREETING_ENABLED', False):
        return False, False
    start_raw = getattr(settings, 'LAUNCH_WINDOW_START', '')
    end_raw = getattr(settings, 'LAUNCH_WINDOW_END', '')
    if not start_raw or not end_raw:
        return False, False
    try:
        start_dt = datetime.fromisoformat(start_raw)
        end_dt = datetime.fromisoformat(end_raw)
    except ValueError:
        return False, False
    if timezone.is_naive(start_dt):
        start_dt = timezone.make_aware(start_dt)
    if timezone.is_naive(end_dt):
        end_dt = timezone.make_aware(end_dt)
    now_dt = timezone.now()
    return (start_dt <= now_dt <= end_dt), False


def _hero_context(request, search_form=None):
    """Build shared context for the homepage hero booking card (supporting session restore & inline errors)."""
    vehicles = Vehicle.objects.all()
    routes = Route.objects.filter(is_active=True)[:8]
    testimonials = Testimonial.objects.filter(is_approved=True)[:3]

    default_date_obj, default_time_obj = get_default_pickup_datetime()
    today_iso = timezone.localtime().date().isoformat()
    saved_flow = request.session.get('booking_flow') or {}

    initial_state = {
        'trip_type': saved_flow.get('trip_type', 'outstation'),
        'trip_mode': saved_flow.get('trip_mode', 'one_way'),
        'airport_direction': saved_flow.get('airport_direction', 'to_airport'),
        'airport_code': saved_flow.get('airport_code', 'PAT'),
        'local_package': saved_flow.get('local_package', '4hr-40km'),
        'pickup': saved_flow.get('pickup', ''),
        'pickup_address': saved_flow.get('pickup_address', ''),
        'pickup_lat': saved_flow.get('pickup_lat', ''),
        'pickup_lng': saved_flow.get('pickup_lng', ''),
        'drop': saved_flow.get('drop', ''),
        'drop_address': saved_flow.get('drop_address', ''),
        'drop_lat': saved_flow.get('drop_lat', ''),
        'drop_lng': saved_flow.get('drop_lng', ''),
        'date': saved_flow.get('date', default_date_obj.isoformat()),
        'return_date': saved_flow.get('return_date', ''),
        'time': saved_flow.get('time', default_time_obj.strftime('%H:%M')),
        'passengers': saved_flow.get('passengers', 4),
        'special_assist_options': saved_flow.get('special_assist_options', []),
        'notes': saved_flow.get('notes', ''),
        'distance_km': saved_flow.get('distance_km'),
        'duration_text': saved_flow.get('duration_text', ''),
    }

    if search_form is not None and search_form.data:
        for field in (
            'trip_type', 'trip_mode', 'airport_direction', 'airport_code', 'local_package',
            'pickup', 'pickup_address', 'pickup_lat', 'pickup_lng',
            'drop', 'drop_address', 'drop_lat', 'drop_lng',
            'date', 'return_date', 'time', 'passengers', 'notes',
        ):
            if field in search_form.data:
                initial_state[field] = search_form.data.get(field, '')
        initial_state['special_assist_options'] = search_form.data.getlist('special_assist_options')

    launch_active, launch_force = _launch_greeting_state(request)

    return {
        'vehicles': vehicles,
        'routes': routes,
        'testimonials': testimonials,
        'star_range': range(1, 6),
        'default_pickup_date': default_date_obj.isoformat(),
        'today_date': today_iso,
        'default_pickup_time': default_time_obj.strftime('%H:%M'),
        'enquiry_form': EnquiryForm(),
        'search_form': search_form,
        'hero_state': initial_state,
        'hero_state_json': json.dumps(initial_state),
        'airport_coords_json': json.dumps(AIRPORT_COORDS),
        'default_pickups_json': json.dumps(DEFAULT_POPULAR_PICKUPS),
        'default_drops_json': json.dumps(DEFAULT_POPULAR_DROPS),
        'maps_provider_name': getattr(settings, 'MAPS_PROVIDER', 'osm'),
        'airport_choices': AIRPORT_CHOICES,
        'local_package_choices': LOCAL_PACKAGE_CHOICES,
        'special_assist_choices': SPECIAL_ASSIST_CHOICES,
        'passenger_range': range(1, 15),
        'launch_greeting_active': launch_active,
        'launch_greeting_force': launch_force,
        'launch_greeting_seconds': getattr(settings, 'LAUNCH_GREETING_SECONDS', 30),
    }


def home(request):
    """Render the GharTak homepage with hero booking card, DB fleet, routes, and testimonials."""
    return render(request, 'core/home.html', _hero_context(request))


# ──────────────────────── PART 2: MAP & DISTANCE APIs ────────────────────────

@require_GET
@rate_limit_ip(limit=40, window=60, key_prefix='places_ac')
def api_places_autocomplete(request):
    """Autocomplete Indian places biased toward Samastipur via configured maps provider."""
    q = (request.GET.get('q') or '').strip()
    if len(q) < 2:
        side = request.GET.get('side', 'pickup')
        defaults = DEFAULT_POPULAR_DROPS if side == 'drop' else DEFAULT_POPULAR_PICKUPS
        return JsonResponse({'results': defaults})
    session_token = (request.GET.get('sessiontoken') or '').strip()
    provider = get_maps_provider()
    results = provider.autocomplete(q, session_token=session_token)
    return JsonResponse({'results': results})


@require_GET
@rate_limit_ip(limit=40, window=60, key_prefix='places_det')
def api_places_details(request):
    """Resolve a Google place_id into coordinates once a user picks a suggestion."""
    place_id = (request.GET.get('place_id') or '').strip()
    if not place_id:
        return JsonResponse({'error': 'Missing place_id.'}, status=400)
    session_token = (request.GET.get('sessiontoken') or '').strip()
    result = get_maps_provider().place_details(place_id, session_token=session_token)
    if not result:
        return JsonResponse({'error': 'Could not resolve place details.'}, status=502)
    return JsonResponse({'result': result})


@require_GET
@rate_limit_ip(limit=20, window=60, key_prefix='places_rev')
def api_places_reverse(request):
    """Reverse-geocode lat/lng via configured maps provider (Nominatim max 1 req/sec)."""
    try:
        lat = float(request.GET.get('lat', ''))
        lng = float(request.GET.get('lng', ''))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Invalid coordinates.'}, status=400)

    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        return JsonResponse({'error': 'Coordinates out of range.'}, status=400)

    provider = get_maps_provider()
    result = provider.reverse(lat, lng)
    if not result:
        return JsonResponse({'error': 'Could not resolve address for this location.'}, status=503)
    return JsonResponse({'result': result})


@require_GET
@rate_limit_ip(limit=30, window=60, key_prefix='distance')
def api_distance(request):
    """Calculate driving distance and duration between two points (30-day cached)."""
    try:
        o_lat = float(request.GET.get('origin_lat', ''))
        o_lng = float(request.GET.get('origin_lng', ''))
        d_lat = float(request.GET.get('dest_lat', ''))
        d_lng = float(request.GET.get('dest_lng', ''))
    except (TypeError, ValueError):
        return JsonResponse({'available': False, 'message': 'Fare discussed on call'}, status=400)

    provider = get_maps_provider()
    info = provider.distance(o_lat, o_lng, d_lat, d_lng)
    if not info:
        return JsonResponse({'available': False, 'message': 'Fare discussed on call'})
    return JsonResponse({'available': True, **info})


# ──────────────────────── PART 3: VEHICLE SELECTION ────────────────────────

def _store_flow_in_session(request, cleaned):
    """Serialize validated BookingSearchFlowForm data into Django session."""
    flow_data = {
        'trip_type': cleaned['trip_type'],
        'trip_mode': cleaned['trip_mode'],
        'airport_direction': cleaned.get('airport_direction') or 'to_airport',
        'airport_code': cleaned.get('airport_code') or 'PAT',
        'local_package': cleaned.get('local_package') or '4hr-40km',
        'pickup': cleaned['pickup'],
        'pickup_address': cleaned.get('pickup_address', ''),
        'pickup_lat': cleaned.get('pickup_lat'),
        'pickup_lng': cleaned.get('pickup_lng'),
        'drop': cleaned.get('drop', ''),
        'drop_address': cleaned.get('drop_address', ''),
        'drop_lat': cleaned.get('drop_lat'),
        'drop_lng': cleaned.get('drop_lng'),
        'date': cleaned['date'].isoformat(),
        'return_date': cleaned['return_date'].isoformat() if cleaned.get('return_date') else '',
        'time': cleaned['time'].strftime('%H:%M'),
        'passengers': int(cleaned['passengers']),
        'special_assist_options': list(cleaned.get('special_assist_options') or []),
        'notes': (cleaned.get('notes') or '').strip(),
    }

    # Resolve server-side driving distance for non-local trips
    if flow_data['trip_type'] != 'local' and flow_data['pickup_lat'] is not None and flow_data['drop_lat'] is not None:
        dist_info = get_maps_provider().distance(
            flow_data['pickup_lat'],
            flow_data['pickup_lng'],
            flow_data['drop_lat'],
            flow_data['drop_lng'],
        )
        if dist_info:
            flow_data['distance_km'] = dist_info['distance_km']
            flow_data['duration_text'] = dist_info['duration_text']
        else:
            flow_data['distance_km'] = None
            flow_data['duration_text'] = ''
    else:
        flow_data['distance_km'] = None
        flow_data['duration_text'] = ''

    # Keep previously chosen vehicle slug if modifying
    prev = request.session.get('booking_flow') or {}
    if prev.get('vehicle_slug'):
        flow_data['vehicle_slug'] = prev['vehicle_slug']

    request.session['booking_flow'] = flow_data
    request.session.modified = True
    return flow_data


def booking_select(request):
    """Part 3: Validate hero booking card, calculate fares per vehicle, and select a cab."""
    if request.method == 'POST':
        form = BookingSearchFlowForm(request.POST)
        if not form.is_valid():
            messages.error(request, 'Please fix the highlighted fields in the booking card.')
            return render(request, 'core/home.html', _hero_context(request, search_form=form), status=400)
        flow = _store_flow_in_session(request, form.cleaned_data)
    else:
        flow = request.session.get('booking_flow')
        if not flow:
            messages.info(request, 'Please enter your trip details to see available cabs and fares.')
            return redirect('core:home')

    passengers = int(flow.get('passengers', 4))
    trip_type = flow.get('trip_type', 'outstation')
    trip_mode = flow.get('trip_mode', 'one_way')
    pickup_date = date.fromisoformat(flow['date'])
    return_date = date.fromisoformat(flow['return_date']) if flow.get('return_date') else None
    pickup_time = datetime.strptime(flow['time'], '%H:%M').time()
    distance_km = flow.get('distance_km')
    local_pkg_code = flow.get('local_package') if trip_type == 'local' else None
    airport_code = flow.get('airport_code') if trip_type == 'airport' else None

    fare_settings = FareSettings.get_solo()
    all_vehicles = list(Vehicle.objects.all())
    eligible = [v for v in all_vehicles if v.is_available and v.seats >= passengers]
    coming_soon = [v for v in all_vehicles if not v.is_available]
    recommended = recommend_vehicle(all_vehicles, passengers)

    vehicle_cards = []
    for v in eligible:
        fare_info = calculate_booking_fare(
            trip_type=trip_type,
            trip_mode=trip_mode,
            vehicle=v,
            distance_km=distance_km,
            pickup_date=pickup_date,
            return_date=return_date,
            pickup_time=pickup_time,
            local_package_code=local_pkg_code,
            airport_code=airport_code,
            fare_settings=fare_settings,
        )
        vehicle_cards.append(
            {
                'vehicle': v,
                'is_recommended': recommended is not None and v.id == recommended.id,
                'fare_info': fare_info,
            }
        )

    trip_type_label = dict(Booking.TRIP_TYPE_CHOICES).get(trip_type, 'Outstation')
    trip_mode_label = dict(Booking.TRIP_MODE_CHOICES).get(trip_mode, 'One Way')
    local_pkg_label = dict(LOCAL_PACKAGE_CHOICES).get(local_pkg_code, '')
    total_distance_km = (
        round(float(distance_km) * (2 if trip_mode == 'round_trip' else 1), 1)
        if distance_km is not None
        else None
    )

    context = {
        'flow': flow,
        'trip_type_label': trip_type_label,
        'trip_mode_label': trip_mode_label,
        'local_pkg_label': local_pkg_label,
        'total_distance_km': total_distance_km,
        'pickup_date_obj': pickup_date,
        'return_date_obj': return_date,
        'pickup_time_obj': pickup_time,
        'vehicle_cards': vehicle_cards,
        'coming_soon_vehicles': coming_soon,
    }
    return render(request, 'core/booking_select.html', context)


# ──────────────────────── PART 4 & 5: PASSENGER DETAILS & CONFIRMATION ────────────────────────

def booking_details(request):
    """Part 4: Capture passenger details, recalculate server-side fare, prevent double submit, and confirm."""
    flow = request.session.get('booking_flow')
    if not flow:
        messages.info(request, 'Your session expired or no trip was selected. Please search your cab again.')
        return redirect('core:home')

    vehicle_slug = (request.GET.get('vehicle') or request.POST.get('vehicle_slug') or flow.get('vehicle_slug') or '').strip()
    if not vehicle_slug:
        messages.warning(request, 'Please select a cab first.')
        return redirect('core:booking_select')

    vehicle = get_object_or_404(Vehicle, slug=vehicle_slug, is_available=True)
    if flow.get('vehicle_slug') != vehicle.slug:
        flow['vehicle_slug'] = vehicle.slug
        request.session['booking_flow'] = flow
        request.session.modified = True

    trip_type = flow['trip_type']
    trip_mode = flow['trip_mode']
    pickup_date = date.fromisoformat(flow['date'])
    return_date = date.fromisoformat(flow['return_date']) if flow.get('return_date') else None
    pickup_time = datetime.strptime(flow['time'], '%H:%M').time()

    # Always recompute distance & fare on the server
    distance_km = flow.get('distance_km')
    if trip_type != 'local' and flow.get('pickup_lat') is not None and flow.get('drop_lat') is not None:
        dist_info = get_maps_provider().distance(
            flow['pickup_lat'],
            flow['pickup_lng'],
            flow['drop_lat'],
            flow['drop_lng'],
        )
        if dist_info:
            distance_km = dist_info['distance_km']
            flow['distance_km'] = distance_km
            flow['duration_text'] = dist_info['duration_text']

    fare_info = calculate_booking_fare(
        trip_type=trip_type,
        trip_mode=trip_mode,
        vehicle=vehicle,
        distance_km=distance_km,
        pickup_date=pickup_date,
        return_date=return_date,
        pickup_time=pickup_time,
        local_package_code=flow.get('local_package') if trip_type == 'local' else None,
        airport_code=flow.get('airport_code') if trip_type == 'airport' else None,
    )
    total_distance_km = (
        round(float(distance_km) * (2 if trip_mode == 'round_trip' else 1), 1)
        if distance_km is not None
        else None
    )

    if request.method == 'POST':
        form = PassengerDetailsForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            # Server-side duplicate submission check (within 2 minutes for same phone & trip)
            two_mins_ago = timezone.now() - timedelta(minutes=2)
            duplicate = Booking.objects.filter(
                phone=cd['phone'],
                pickup=flow['pickup'],
                drop=flow.get('drop', ''),
                date=pickup_date,
                vehicle=vehicle,
                created_at__gte=two_mins_ago,
            ).first()
            if duplicate:
                return redirect('core:booking_confirmed', booking_id=duplicate.booking_code)

            local_pkg = None
            if fare_info.get('package_id'):
                local_pkg = LocalPackage.objects.filter(id=fare_info['package_id']).first()

            combined_notes = (cd.get('notes') or '').strip()
            if flow.get('notes') and not combined_notes:
                combined_notes = flow['notes']
            elif flow.get('notes') and combined_notes and flow['notes'] != combined_notes:
                combined_notes = f'{flow["notes"]} | {combined_notes}'

            booking = Booking.objects.create(
                trip_type=trip_type,
                trip_mode=trip_mode,
                airport_direction=flow.get('airport_direction', '') if trip_type == 'airport' else '',
                local_package=local_pkg,
                pickup=flow['pickup'],
                pickup_address=flow.get('pickup_address', ''),
                pickup_lat=flow.get('pickup_lat'),
                pickup_lng=flow.get('pickup_lng'),
                drop=flow.get('drop', ''),
                drop_address=flow.get('drop_address', ''),
                drop_lat=flow.get('drop_lat'),
                drop_lng=flow.get('drop_lng'),
                date=pickup_date,
                return_date=return_date,
                time=pickup_time,
                passengers=int(flow.get('passengers', 4)),
                distance_km=total_distance_km,
                duration_text=flow.get('duration_text', ''),
                special_assist_options=flow.get('special_assist_options', []),
                name=cd['name'],
                phone=cd['phone'],
                alternate_phone=cd.get('alternate_phone', ''),
                email=cd.get('email', ''),
                exact_address=cd['exact_address'],
                payment_method=cd['payment_method'],
                agreed_terms=cd['agreed_terms'],
                vehicle=vehicle,
                estimated_fare=fare_info['estimated_fare'],
                fare_breakdown=fare_info,
                status='new_request',
                source='website',
                notes=combined_notes,
            )

            notify_owner_email(booking)
            notify_owner_whatsapp(booking)

            request.session.pop('booking_flow', None)
            request.session.modified = True
            return redirect('core:booking_confirmed', booking_id=booking.booking_code)

        messages.error(request, 'Please correct the highlighted fields below.')
    else:
        form = PassengerDetailsForm(initial={'notes': flow.get('notes', '')})

    context = {
        'flow': flow,
        'vehicle': vehicle,
        'fare_info': fare_info,
        'form': form,
        'trip_type_label': dict(Booking.TRIP_TYPE_CHOICES).get(trip_type, 'Outstation'),
        'trip_mode_label': dict(Booking.TRIP_MODE_CHOICES).get(trip_mode, 'One Way'),
        'local_pkg_label': dict(LOCAL_PACKAGE_CHOICES).get(flow.get('local_package'), ''),
        'total_distance_km': total_distance_km,
        'pickup_date_obj': pickup_date,
        'return_date_obj': return_date,
        'pickup_time_obj': pickup_time,
        'payment_online_enabled': getattr(settings, 'PAYMENT_ONLINE_ENABLED', False),
    }
    return render(request, 'core/booking_details.html', context)


def booking_confirmed(request, booking_id):
    """Part 5: Display booking confirmation page with WhatsApp link and printable slip."""
    booking = get_object_or_404(Booking.objects.select_related('vehicle', 'local_package'), booking_code=booking_id)
    whatsapp_url = build_booking_whatsapp_url(booking)
    return render(
        request,
        'core/booking_confirmed.html',
        {
            'booking': booking,
            'whatsapp_url': whatsapp_url,
            'google_maps_route_url': build_google_maps_route_url(booking),
        },
    )


def booking_slip(request, booking_id):
    """Printable booking slip / PDF view."""
    booking = get_object_or_404(Booking.objects.select_related('vehicle', 'local_package'), booking_code=booking_id)
    return render(request, 'core/booking_slip.html', {'booking': booking})


# ──────────────────────── PART 6: TRACK BOOKING & POLICIES ────────────────────────

def booking_track(request):
    """Track booking status and assigned driver details using Booking ID + mobile number."""
    booking = None
    not_found = False

    if request.method == 'POST' or (request.GET.get('booking_code') and request.GET.get('phone')):
        data = request.POST if request.method == 'POST' else request.GET
        form = TrackBookingForm(data)
        if form.is_valid():
            code = form.cleaned_data['booking_code']
            phone = form.cleaned_data['phone']
            booking = Booking.objects.select_related('vehicle').filter(
                booking_code__iexact=code,
                phone=phone,
            ).first()
            if not booking:
                not_found = True
    else:
        form = TrackBookingForm()

    status_steps = [
        ('new_request', 'New Request'),
        ('called', 'Called'),
        ('fare_quoted', 'Fare Quoted'),
        ('confirmed', 'Confirmed'),
        ('driver_assigned', 'Driver Assigned'),
        ('completed', 'Completed'),
    ]
    step_order = {key: idx for idx, (key, _) in enumerate(status_steps)}
    current_step_idx = step_order.get(booking.status, 0) if booking else -1
    show_final_fare = booking.show_final_fare_to_customer() if booking else False

    return render(
        request,
        'core/booking_track.html',
        {
            'form': form,
            'booking': booking,
            'not_found': not_found,
            'status_steps': status_steps,
            'current_step_idx': current_step_idx,
            'show_final_fare': show_final_fare,
        },
    )


@staff_member_required
def admin_dashboard(request):
    """Staff-only operational dashboard at /admin/dashboard/."""
    today = timezone.localdate()
    overdue_cutoff = timezone.now() - timedelta(minutes=15)

    todays_requests = Booking.objects.filter(created_at__date=today).count()
    pending_calls_qs = Booking.objects.select_related('vehicle').filter(status='new_request')
    pending_calls_count = pending_calls_qs.count()
    confirmed_rides_count = Booking.objects.filter(status__in=('confirmed', 'driver_assigned')).count()
    completed_rides_count = Booking.objects.filter(status='completed').count()

    month_total_fare = (
        Booking.objects.filter(
            created_at__year=today.year,
            created_at__month=today.month,
            status__in=('confirmed', 'driver_assigned', 'completed'),
        ).aggregate(total=Sum('final_fare'))['total']
        or 0
    )

    recent_pending = pending_calls_qs.order_by('created_at')[:20]

    return render(
        request,
        'core/admin_dashboard.html',
        {
            'today': today,
            'overdue_cutoff': overdue_cutoff,
            'todays_requests': todays_requests,
            'pending_calls_count': pending_calls_count,
            'confirmed_rides_count': confirmed_rides_count,
            'completed_rides_count': completed_rides_count,
            'month_total_fare': month_total_fare,
            'recent_pending': recent_pending,
        },
    )


def policy_page(request, slug):
    """Dedicated printable/tabbed Terms, Privacy, and Cancellation Policy view."""
    policies = {
        'terms': {
            'title': 'Terms & Conditions',
            'items': [
                'All per-km fares include standard AC usage and fuel.',
                'Tolls, state border permits, and airport/hospital parking are billed at actuals with receipts.',
                'For Round Trip journeys, minimum daily distance and driver allowance apply as displayed in the fare breakdown.',
                'GharTak Cab drivers are ID-verified and follow safe family driving norms.',
            ],
        },
        'cancellation': {
            'title': 'Cancellation & Rescheduling Policy',
            'items': [
                'Free cancellation or rescheduling up to 3 hours before scheduled pickup time.',
                'For urgent modifications within 3 hours, call our 24×7 Samastipur desk at +91 98350 80380.',
                'No online advance is mandatory for Pay-to-Driver (Cash/UPI) bookings.',
            ],
        },
        'privacy': {
            'title': 'Privacy Policy',
            'items': [
                'Pickup coordinates, addresses, and phone numbers are used strictly to dispatch your cab and share ride updates.',
                'We never sell or share customer contact information with third-party marketers.',
            ],
        },
    }
    policy = policies.get(slug, policies['terms'])
    return render(request, 'core/policy.html', {'policy': policy, 'slug': slug})


# ──────────────────────── LEGACY / DIRECT ROUTES + ENQUIRY + CHATBOT ────────────────────────

def search_cabs(request):
    """Show available vehicles and estimated fares for direct route/URL searches."""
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

    context = {
        'search_form': form,
        'trip': trip,
        'trip_date_str': raw_date,
        'trip_time_str': raw_time,
        'trip_type_label': dict(Booking.TRIP_TYPE_CHOICES).get(trip['trip_type'], 'Outstation'),
        'trip_mode_label': dict(Booking.TRIP_MODE_CHOICES).get(trip['trip_mode'], 'One Way'),
        'matched_route': matched_route,
        'vehicle_results': vehicle_results,
        'trip_query': trip_query,
        'has_query': has_query,
    }
    return render(request, 'core/search.html', context)


def book_cab(request, slug):
    """Direct vehicle booking page (/book/<slug>/)."""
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
            eff_dist, estimated_fare = calculate_fare(matched_route, booking.trip_mode, vehicle)
            booking.distance_km = eff_dist
            booking.duration_text = matched_route.duration_text if matched_route else ''
            booking.estimated_fare = estimated_fare
            booking.status = 'new_request'
            booking.save()
            notify_owner_email(booking)
            notify_owner_whatsapp(booking)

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

    return render(
        request,
        'core/book.html',
        {
            'vehicle': vehicle,
            'form': form,
            'matched_route': matched_route,
            'effective_distance': effective_distance,
            'estimated_fare': estimated_fare,
        },
    )


def booking_confirmation(request, booking_code):
    """Show booking confirmation ID, trip summary, and pre-filled WhatsApp dispatch link."""
    booking = get_object_or_404(Booking.objects.select_related('vehicle'), booking_code=booking_code)
    whatsapp_url = build_booking_whatsapp_url(booking)
    return render(
        request,
        'core/confirmation.html',
        {'booking': booking, 'whatsapp_url': whatsapp_url},
    )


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
@rate_limit_ip(limit=40, window=60, key_prefix='chat_api')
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

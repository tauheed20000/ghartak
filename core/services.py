from urllib.parse import quote

from .models import Route

WHATSAPP_NUMBER = '919835080380'

SAMASTIPUR_LOCALITIES = (
    'samastipur',
    'maheshpati',
    'ujiarpur',
    'kashipur',
    'tajpur',
    'rosera',
    'dalsinghsarai',
    'patori',
    'kalyanpur',
    'pusa',
    'station road',
)


def _normalize_place(text):
    return ' '.join((text or '').strip().lower().split())


def _place_matches(user_place, city_name):
    user_norm = _normalize_place(user_place)
    city_norm = _normalize_place(city_name)
    if not user_norm or not city_norm:
        return False
    if city_norm in user_norm:
        return True
    if city_norm == 'samastipur' and any(loc in user_norm for loc in SAMASTIPUR_LOCALITIES):
        return True
    return False


def find_matching_route(pickup, drop):
    """Find the best matching active Route (either direction) by city/locality name."""
    if not pickup or not drop:
        return None

    routes = list(Route.objects.filter(is_active=True))
    # Sort longest destination/origin names first so "Patna Airport" beats "Patna".
    routes.sort(key=lambda r: len(r.to_city) + len(r.from_city), reverse=True)

    for route in routes:
        forward = _place_matches(pickup, route.from_city) and _place_matches(drop, route.to_city)
        reverse = _place_matches(pickup, route.to_city) and _place_matches(drop, route.from_city)
        if forward or reverse:
            return route
    return None


def calculate_fare(route, trip_mode, vehicle):
    """Return (effective_distance_km, estimated_fare) or (None, None) when route/rate is unknown."""
    if route is None or vehicle is None:
        return None, None
    multiplier = 2 if trip_mode == 'round_trip' else 1
    effective_distance = route.distance_km * multiplier
    if vehicle.rate_per_km <= 0:
        return effective_distance, None
    return effective_distance, effective_distance * vehicle.rate_per_km


def build_booking_whatsapp_url(booking):
    """Build a pre-filled WhatsApp click-to-chat URL for a confirmed booking."""
    fare_line = f'₹{booking.estimated_fare:,}' if booking.estimated_fare else 'Fare on call'
    mode_str = booking.get_trip_mode_display() if booking.trip_type != 'local' else 'Local Package'
    lines = [
        f'Namaste GharTak Cab! Booking Confirmation ({booking.booking_code})',
        f'Name: {booking.name} (+91 {booking.phone})',
        f'Service: {booking.get_trip_type_display()} ({mode_str})',
        f'Cab: {booking.vehicle.name} ({booking.passengers} Passengers)',
        f'Pickup: {booking.pickup}',
    ]
    if booking.exact_address:
        lines.append(f'Pickup Landmark: {booking.exact_address}')
    if booking.drop:
        lines.append(f'Drop: {booking.drop}')
    elif booking.local_package:
        lines.append(f'Package: {booking.local_package.name}')
    if booking.distance_km:
        lines.append(f'Distance: {booking.distance_km} km ({booking.duration_text or "approx"})')
    date_line = f'Date & Time: {booking.date.strftime("%d %b %Y")} at {booking.time.strftime("%I:%M %p")}'
    if booking.return_date:
        date_line += f' (Return: {booking.return_date.strftime("%d %b %Y")})'
    lines.append(date_line)
    if booking.special_assist_options:
        lines.append(f'Special Assist: {", ".join(booking.special_assist_options)}')
    lines.append(f'Estimated Fare: {fare_line}')
    if booking.notes:
        lines.append(f'Notes: {booking.notes}')
    return f'https://wa.me/{WHATSAPP_NUMBER}?text={quote("\n".join(lines))}'


def build_google_maps_route_url(booking):
    """Build a free Google Maps Directions link for pickup -> drop (no API quota cost)."""
    if not booking.drop:
        return ''
    if booking.pickup_lat is not None and booking.pickup_lng is not None:
        origin = f'{booking.pickup_lat},{booking.pickup_lng}'
    else:
        origin = booking.pickup
    if booking.drop_lat is not None and booking.drop_lng is not None:
        dest = f'{booking.drop_lat},{booking.drop_lng}'
    else:
        dest = booking.drop
    return (
        'https://www.google.com/maps/dir/?api=1&travelmode=driving'
        f'&origin={quote(str(origin))}&destination={quote(str(dest))}'
    )

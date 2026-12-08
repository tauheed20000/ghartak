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
    """Return (effective_distance_km, estimated_fare) or (None, None) when route is unknown."""
    if route is None or vehicle is None:
        return None, None
    multiplier = 2 if trip_mode == 'round_trip' else 1
    effective_distance = route.distance_km * multiplier
    return effective_distance, effective_distance * vehicle.rate_per_km


def build_booking_whatsapp_url(booking):
    """Build a pre-filled WhatsApp click-to-chat URL for a confirmed booking."""
    fare_line = f'₹{booking.estimated_fare:,}' if booking.estimated_fare else 'Fare on call'
    lines = [
        f'Namaste GharTak Cab! New Booking Request ({booking.booking_code})',
        f'Customer: {booking.name} (+91 {booking.phone})',
        f'Service: {booking.get_trip_type_display()} ({booking.get_trip_mode_display()})',
        f'Vehicle: {booking.vehicle.name}',
        f'Pickup: {booking.pickup}',
        f'Drop: {booking.drop}',
        f'Date & Time: {booking.date.strftime("%d %b %Y")} at {booking.time.strftime("%I:%M %p")}',
        f'Estimated Fare: {fare_line}',
    ]
    if booking.notes:
        lines.append(f'Notes: {booking.notes}')
    return f'https://wa.me/{WHATSAPP_NUMBER}?text={quote("\n".join(lines))}'

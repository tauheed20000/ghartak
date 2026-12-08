from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from .models import AirportFare, FareSettings, LocalPackage


def get_default_pickup_datetime():
    """Return today's date and the next round half-hour >= 2 hours from now."""
    now = timezone.localtime()
    target = now + timedelta(hours=2)
    minute = target.minute
    if minute == 0:
        rounded = target.replace(second=0, microsecond=0)
    elif minute <= 30:
        rounded = target.replace(minute=30, second=0, microsecond=0)
    else:
        rounded = (target + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    return rounded.date(), rounded.time()


def is_night_pickup(pickup_time):
    """Return True when pickup time falls between 10:00 PM (22:00) and 6:00 AM (06:00)."""
    if pickup_time is None:
        return False
    return pickup_time.hour >= 22 or pickup_time.hour < 6


def recommend_vehicle(vehicles, passengers):
    """Auto-select the best vehicle for passenger count: <=4 Hatch/Sedan, 5-7 MPV, 8+ Tempo."""
    eligible = [v for v in vehicles if v.is_available and v.seats >= passengers]
    if not eligible:
        return None

    if passengers <= 4:
        preferred = ('hatchback', 'sedan', 'mpv', 'tempo')
    elif passengers <= 7:
        preferred = ('mpv', 'tempo', 'sedan', 'hatchback')
    else:
        preferred = ('tempo', 'mpv', 'sedan', 'hatchback')

    for cat in preferred:
        for v in eligible:
            if v.category == cat:
                return v
    return eligible[0]


def calculate_booking_fare(
    *,
    trip_type,
    trip_mode,
    vehicle,
    distance_km=None,
    pickup_date=None,
    return_date=None,
    pickup_time=None,
    local_package_code=None,
    airport_code=None,
    fare_settings=None,
):
    """
    Calculate server-side fare and itemized breakdown using admin-configured models.
    Never returns a numeric fare if the applicable rate/package price is 0 (returns None -> 'Fare on call').
    """
    settings_obj = fare_settings or FareSettings.get_solo()
    night_fee = settings_obj.night_charge if is_night_pickup(pickup_time) else 0
    assist_fee = settings_obj.special_assist_fee if trip_type == 'special_assist' else 0
    note = 'Tolls, parking and state permit extra, if applicable.'

    # 1. Local Rental (package price per vehicle)
    if trip_type == 'local':
        pkg = None
        if local_package_code:
            pkg = LocalPackage.objects.filter(
                code=local_package_code,
                vehicle=vehicle,
                is_active=True,
            ).first()
        if pkg is None or pkg.price <= 0:
            return {
                'estimated_fare': None,
                'fare_on_call': True,
                'items': [],
                'package_id': pkg.id if pkg else None,
                'note': note,
            }

        items = [{'label': f'Local Package ({pkg.name})', 'amount': pkg.price}]
        total = pkg.price
        if night_fee > 0:
            items.append({'label': 'Night Pickup Charge (10 PM – 6 AM)', 'amount': night_fee})
            total += night_fee

        return {
            'estimated_fare': int(total),
            'fare_on_call': False,
            'items': items,
            'package_id': pkg.id,
            'note': note,
        }

    # 2. Airport Transfer (fixed price from AirportFare if set, else falls through to km × rate)
    if trip_type == 'airport' and airport_code:
        af = AirportFare.objects.filter(
            airport_code=airport_code,
            vehicle=vehicle,
            is_active=True,
        ).first()
        if af and af.fixed_price > 0:
            multiplier = 2 if trip_mode == 'round_trip' else 1
            base = af.fixed_price * multiplier
            label = f'{af.airport_name} Fixed Transfer' + (' (Round Trip)' if multiplier == 2 else '')
            items = [{'label': label, 'amount': base}]
            total = base
            if night_fee > 0:
                items.append({'label': 'Night Pickup Charge (10 PM – 6 AM)', 'amount': night_fee})
                total += night_fee
            return {
                'estimated_fare': int(total),
                'fare_on_call': False,
                'items': items,
                'package_id': None,
                'note': note,
            }

    # 3. Distance-based calculation (Outstation, Special Assist, or Airport fallback)
    if not vehicle or vehicle.rate_per_km <= 0 or distance_km is None:
        return {
            'estimated_fare': None,
            'fare_on_call': True,
            'items': [],
            'package_id': None,
            'note': note,
        }

    km_val = float(Decimal(str(distance_km)))
    items = []

    if trip_mode == 'round_trip':
        days = 1
        if pickup_date and return_date and return_date >= pickup_date:
            days = (return_date - pickup_date).days + 1
        min_total_km = settings_obj.min_km_per_day_round_trip * days
        billable_km = max(km_val * 2.0, float(min_total_km))
        base = round(billable_km * vehicle.rate_per_km)
        items.append(
            {
                'label': f'Round Trip Base ({billable_km:.1f} km × ₹{vehicle.rate_per_km}/km)',
                'amount': base,
            }
        )
        total = base
        if settings_obj.driver_allowance_per_day > 0:
            allowance = settings_obj.driver_allowance_per_day * days
            items.append(
                {
                    'label': f'Driver Allowance ({days} day{"s" if days > 1 else ""} × ₹{settings_obj.driver_allowance_per_day})',
                    'amount': allowance,
                }
            )
            total += allowance
    else:
        billable_km = max(km_val, float(settings_obj.min_km_one_way))
        base = round(billable_km * vehicle.rate_per_km)
        items.append(
            {
                'label': f'One Way Base ({billable_km:.1f} km × ₹{vehicle.rate_per_km}/km)',
                'amount': base,
            }
        )
        total = base

    if night_fee > 0:
        items.append({'label': 'Night Pickup Charge (10 PM – 6 AM)', 'amount': night_fee})
        total += night_fee

    if assist_fee > 0:
        items.append({'label': 'Special Assistance Care Fee', 'amount': assist_fee})
        total += assist_fee

    return {
        'estimated_fare': int(total),
        'fare_on_call': False,
        'items': items,
        'package_id': None,
        'note': note,
    }

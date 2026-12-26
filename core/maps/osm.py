import json
import math
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from core.models import DistanceCache

from .base import BaseMapsProvider
from .places_catalog import nearest_known_place, search_known_places

SAMASTIPUR_LAT = 25.86
SAMASTIPUR_LON = 85.78
NOMINATIM_USER_AGENT = 'GharTakCab/1.0 (info@ghartakcab.com)'
NOMINATIM_LOCK_KEY = 'nominatim_last_request_ts'
HTTP_TIMEOUT_SECONDS = 5
AUTOCOMPLETE_TIMEOUT_SECONDS = 5
ROAD_CIRCUITY_FACTOR = 1.32
AVERAGE_HIGHWAY_SPEED_KMH = 40.0


def _haversine_km(lat1, lng1, lat2, lng2):
    """Great-circle distance between two lat/lng coordinates in kilometres."""
    radius_km = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)
    a = math.sin(d_phi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    return 2.0 * radius_km * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def _road_estimate(o_lat, o_lng, d_lat, d_lng):
    """Fallback road-adjusted estimate when live OSRM servers are unreachable."""
    straight_km = _haversine_km(o_lat, o_lng, d_lat, d_lng)
    dist_km = round(max(1.0, straight_km * ROAD_CIRCUITY_FACTOR), 1)
    dur_mins = max(5, int(round((dist_km / AVERAGE_HIGHWAY_SPEED_KMH) * 60.0)))
    return {
        'distance_km': dist_km,
        'duration_minutes': dur_mins,
        'duration_text': format_duration(dur_mins),
        'cached': False,
        'approx': True,
    }


_road_estimate = estimate_road_distance = _road_estimate


def format_duration(minutes):
    """Format duration in minutes into e.g. '3 hr 10 min' or '45 min'."""
    mins = max(1, int(round(minutes)))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f'{hours} hr {rem} min'
    if hours:
        return f'{hours} hr'
    return f'{rem} min'


def _coord_key(lat, lng):
    return f'{float(lat):.4f},{float(lng):.4f}'


def get_cached_distance(o_lat, o_lng, d_lat, d_lng):
    """Return 30-day DistanceCache hit (bidirectional) or None."""
    origin_key = _coord_key(o_lat, o_lng)
    dest_key = _coord_key(d_lat, d_lng)
    cutoff = timezone.now() - timedelta(days=30)

    cached = (
        DistanceCache.objects.filter(
            origin_key=origin_key,
            dest_key=dest_key,
            updated_at__gte=cutoff,
        ).first()
        or DistanceCache.objects.filter(
            origin_key=dest_key,
            dest_key=origin_key,
            updated_at__gte=cutoff,
        ).first()
    )
    if not cached:
        return None
    return {
        'distance_km': float(cached.distance_km),
        'duration_minutes': cached.duration_minutes,
        'duration_text': format_duration(cached.duration_minutes),
        'cached': True,
    }


def save_cached_distance(o_lat, o_lng, d_lat, d_lng, dist_km, dur_mins):
    """Persist driving distance & duration for 30-day bidirectional reuse."""
    DistanceCache.objects.update_or_create(
        origin_key=_coord_key(o_lat, o_lng),
        dest_key=_coord_key(d_lat, d_lng),
        defaults={
            'origin_lat': o_lat,
            'origin_lng': o_lng,
            'dest_lat': d_lat,
            'dest_lng': d_lng,
            'distance_km': dist_km,
            'duration_minutes': dur_mins,
        },
    )


def _ascii_fold(text):
    return ''.join(
        ch for ch in unicodedata.normalize('NFKD', (text or ''))
        if not unicodedata.combining(ch)
    ).strip().lower()


class OSMProvider(BaseMapsProvider):
    """Free OpenStreetMap stack: Photon autocomplete, Nominatim reverse, OSRM driving distance."""

    def autocomplete(self, query, session_token=''):
        q = ' '.join((query or '').strip().split())
        if len(q) < 2:
            return []

        cache_key = f'ac:osm:{_ascii_fold(q)}'
        cached_results = cache.get(cache_key)
        if cached_results is not None:
            return cached_results

        params = urllib.parse.urlencode(
            {
                'q': q,
                'limit': 15,
                'lat': SAMASTIPUR_LAT,
                'lon': SAMASTIPUR_LON,
                'lang': 'en',
            }
        )
        url = f'https://photon.komoot.io/api/?{params}'
        req = urllib.request.Request(url, headers={'User-Agent': NOMINATIM_USER_AGENT})
        payload = None
        try:
            with urllib.request.urlopen(req, timeout=AUTOCOMPLETE_TIMEOUT_SECONDS) as resp:
                payload = json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, ValueError):
            payload = None

        results = []
        seen = set()

        # Start with exact curated Bihar matches first when relevant so key local landmarks rank cleanly
        for local_item in search_known_places(q, limit=3):
            key = (_ascii_fold(local_item['name']), _ascii_fold(local_item['address']))
            if key not in seen:
                seen.add(key)
                results.append(local_item)

        if payload:
            for feat in payload.get('features', []):
                props = feat.get('properties', {})
                coords = feat.get('geometry', {}).get('coordinates', [])
                if len(coords) < 2:
                    continue

                country_code = (props.get('countrycode') or '').upper()
                country = (props.get('country') or '').lower()
                if country_code != 'IN' and country != 'india':
                    continue

                lng, lat = float(coords[0]), float(coords[1])
                raw_name = (
                    props.get('name')
                    or props.get('locality')
                    or props.get('city')
                    or props.get('county')
                    or props.get('state')
                    or ''
                ).strip()
                if not raw_name:
                    continue

                # Clean unicode macrons (e.g. Samastīpur -> Samastipur) for clean matching
                name = ''.join(
                    ch for ch in unicodedata.normalize('NFKD', raw_name)
                    if not unicodedata.combining(ch)
                )

                addr_parts = [
                    p
                    for p in (
                        props.get('street'),
                        props.get('locality'),
                        props.get('city') or props.get('town') or props.get('village'),
                        props.get('county'),
                        props.get('state'),
                        'India',
                    )
                    if p and _ascii_fold(p) != _ascii_fold(name)
                ]
                dedup_parts = []
                seen_parts = set()
                for p in addr_parts:
                    pf = _ascii_fold(p)
                    if pf not in seen_parts:
                        seen_parts.add(pf)
                        dedup_parts.append(p.strip())
                address = ', '.join(dedup_parts[:5]) or 'Bihar, India'

                dedup_key = (_ascii_fold(name), _ascii_fold(address))
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)

                results.append(
                    {
                        'name': name,
                        'address': address,
                        'display_name': f'{name}, {address}' if address else name,
                        'lat': round(lat, 6),
                        'lng': round(lng, 6),
                    }
                )
                if len(results) >= 5:
                    break

        results = results[:5]
        if results:
            cache.set(cache_key, results, timeout=86400)

        return results

    def reverse(self, lat, lng):
        # Enforce max 1 req/sec to Nominatim
        last_ts = cache.get(NOMINATIM_LOCK_KEY)
        now_ts = time.monotonic()
        if last_ts is not None:
            elapsed = now_ts - float(last_ts)
            if elapsed < 1.0:
                time.sleep(1.0 - elapsed)
        cache.set(NOMINATIM_LOCK_KEY, time.monotonic(), timeout=5)

        params = urllib.parse.urlencode(
            {
                'format': 'jsonv2',
                'lat': f'{float(lat):.6f}',
                'lon': f'{float(lng):.6f}',
                'accept-language': 'en',
                'zoom': 16,
            }
        )
        url = f'https://nominatim.openstreetmap.org/reverse?{params}'
        req = urllib.request.Request(
            url,
            headers={
                'User-Agent': NOMINATIM_USER_AGENT,
                'Accept-Language': 'en',
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
                data = json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, ValueError):
            return nearest_known_place(lat, lng)

        addr = data.get('address', {})
        name = (
            data.get('name')
            or addr.get('road')
            or addr.get('suburb')
            or addr.get('village')
            or addr.get('town')
            or addr.get('city')
            or addr.get('county')
            or ''
        )
        if not name:
            return nearest_known_place(lat, lng)

        parts = [
            p
            for p in (
                addr.get('suburb') or addr.get('village') or addr.get('town'),
                addr.get('city') or addr.get('county') or addr.get('state_district'),
                addr.get('state'),
                'India',
            )
            if p and p.lower() != str(name).lower()
        ]
        address = ', '.join(dict.fromkeys(parts)) or data.get('display_name', '')
        return {
            'name': str(name).strip(),
            'address': str(address).strip(),
            'display_name': f'{name}, {address}' if address else str(name),
            'lat': round(float(lat), 6),
            'lng': round(float(lng), 6),
        }

    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        o_lat, o_lng = float(origin_lat), float(origin_lng)
        d_lat, d_lng = float(dest_lat), float(dest_lng)

        if math.isclose(o_lat, d_lat, abs_tol=1e-4) and math.isclose(o_lng, d_lng, abs_tol=1e-4):
            return None

        cached = get_cached_distance(o_lat, o_lng, d_lat, d_lng)
        if cached:
            return cached

        osrm_urls = [
            (
                'https://router.project-osrm.org/route/v1/driving/'
                f'{o_lng:.6f},{o_lat:.6f};{d_lng:.6f},{d_lat:.6f}?overview=false'
            ),
            (
                'https://routing.openstreetmap.de/routed-car/route/v1/driving/'
                f'{o_lng:.6f},{o_lat:.6f};{d_lng:.6f},{d_lat:.6f}?overview=false'
            ),
        ]

        data = None
        for url in osrm_urls:
            req = urllib.request.Request(url, headers={'User-Agent': NOMINATIM_USER_AGENT})
            try:
                with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
                    candidate = json.loads(resp.read().decode('utf-8'))
                if candidate.get('code') == 'Ok' and candidate.get('routes'):
                    data = candidate
                    break
            except (urllib.error.URLError, TimeoutError, ValueError):
                continue

        if not data:
            return _road_estimate(o_lat, o_lng, d_lat, d_lng)

        routes = data.get('routes') or []
        route0 = routes[0]
        dist_km = round(float(route0['distance']) / 1000.0, 1)
        dur_mins = max(1, int(round(float(route0['duration']) / 60.0)))

        save_cached_distance(o_lat, o_lng, d_lat, d_lng, dist_km, dur_mins)
        return {
            'distance_km': dist_km,
            'duration_minutes': dur_mins,
            'duration_text': format_duration(dur_mins),
            'cached': False,
        }

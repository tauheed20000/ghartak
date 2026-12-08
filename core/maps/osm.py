import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta

from django.core.cache import cache
from django.utils import timezone

from core.models import DistanceCache

from .base import BaseMapsProvider

SAMASTIPUR_LAT = 25.86
SAMASTIPUR_LON = 85.78
NOMINATIM_USER_AGENT = 'GharTakCab/1.0 (info@ghartakcab.com)'
NOMINATIM_LOCK_KEY = 'nominatim_last_request_ts'
HTTP_TIMEOUT_SECONDS = 15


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


class OSMProvider(BaseMapsProvider):
    """Free OpenStreetMap stack: Photon autocomplete, Nominatim reverse, OSRM driving distance."""

    def autocomplete(self, query):
        q = (query or '').strip()
        if len(q) < 3:
            return []

        params = urllib.parse.urlencode(
            {
                'q': q,
                'limit': 12,
                'lat': SAMASTIPUR_LAT,
                'lon': SAMASTIPUR_LON,
                'lang': 'en',
            }
        )
        url = f'https://photon.komoot.io/api/?{params}'
        req = urllib.request.Request(url, headers={'User-Agent': NOMINATIM_USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SECONDS) as resp:
                payload = json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, ValueError):
            return []

        results = []
        seen = set()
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
            name = (
                props.get('name')
                or props.get('locality')
                or props.get('city')
                or props.get('county')
                or props.get('state')
                or ''
            ).strip()
            if not name:
                continue

            addr_parts = [
                p
                for p in (
                    props.get('street'),
                    props.get('locality'),
                    props.get('city') or props.get('town') or props.get('village'),
                    props.get('county'),
                    props.get('state'),
                )
                if p and p.strip().lower() != name.lower()
            ]
            # Deduplicate consecutive address parts preserving order
            dedup_parts = list(dict.fromkeys(addr_parts))
            address = ', '.join(dedup_parts[:4]) or 'Bihar, India'
            dedup_key = (name.lower(), round(lat, 3), round(lng, 3))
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
            return None

        addr = data.get('address', {})
        name = (
            data.get('name')
            or addr.get('road')
            or addr.get('suburb')
            or addr.get('village')
            or addr.get('town')
            or addr.get('city')
            or addr.get('county')
            or 'Selected Pin'
        )
        parts = [
            p
            for p in (
                addr.get('suburb') or addr.get('village') or addr.get('town'),
                addr.get('city') or addr.get('county') or addr.get('state_district'),
                addr.get('state'),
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
        if cached:
            return {
                'distance_km': float(cached.distance_km),
                'duration_minutes': cached.duration_minutes,
                'duration_text': format_duration(cached.duration_minutes),
                'cached': True,
            }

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
            return None

        routes = data.get('routes') or []

        route0 = routes[0]
        dist_km = round(float(route0['distance']) / 1000.0, 1)
        dur_mins = max(1, int(round(float(route0['duration']) / 60.0)))

        DistanceCache.objects.update_or_create(
            origin_key=origin_key,
            dest_key=dest_key,
            defaults={
                'origin_lat': o_lat,
                'origin_lng': o_lng,
                'dest_lat': d_lat,
                'dest_lng': d_lng,
                'distance_km': dist_km,
                'duration_minutes': dur_mins,
            },
        )
        return {
            'distance_km': dist_km,
            'duration_minutes': dur_mins,
            'duration_text': format_duration(dur_mins),
            'cached': False,
        }

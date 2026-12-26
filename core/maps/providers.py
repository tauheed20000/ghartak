import json
import math
import urllib.error
import urllib.parse
import urllib.request

from .base import BaseMapsProvider
from .osm import (
    OSMProvider,
    estimate_road_distance,
    format_duration,
    get_cached_distance,
    save_cached_distance,
)

SAMASTIPUR_BIAS = '25.86,85.78'
GOOGLE_HTTP_TIMEOUT = 8


class GoogleMapsProvider(BaseMapsProvider):
    """
    Cost-safe Google Maps Places + Distance Matrix provider:
    - Uses session tokens + lazy /api/places/details/ so keystrokes never call Place Details 5x
    - Reuses 30-day DistanceCache so popular Bihar routes cost Rs 0 on repeat checks
    - Falls back cleanly to OSMProvider / road-adjusted estimate on missing key, timeout, or quota cap
    """

    def __init__(self, api_key=''):
        self.api_key = (api_key or '').strip()

    def autocomplete(self, query, session_token=''):
        q = ' '.join((query or '').strip().split())
        if len(q) < 2:
            return []
        if not self.api_key:
            return OSMProvider().autocomplete(q)

        query_params = {
            'input': q,
            'components': 'country:in',
            'location': SAMASTIPUR_BIAS,
            'radius': 250000,
            'key': self.api_key,
        }
        if session_token:
            query_params['sessiontoken'] = session_token

        url = f'https://maps.googleapis.com/maps/api/place/autocomplete/json?{urllib.parse.urlencode(query_params)}'
        try:
            with urllib.request.urlopen(url, timeout=GOOGLE_HTTP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8'))
        except (urllib.error.URLError, TimeoutError, ValueError):
            return OSMProvider().autocomplete(q)

        status = data.get('status')
        if status not in ('OK', 'ZERO_RESULTS'):
            return OSMProvider().autocomplete(q)

        results = []
        for pred in (data.get('predictions') or [])[:5]:
            place_id = pred.get('place_id') or ''
            struct = pred.get('structured_formatting', {})
            main_text = struct.get('main_text') or pred.get('description', '')
            sec_text = struct.get('secondary_text') or 'India'
            results.append(
                {
                    'name': main_text,
                    'address': sec_text,
                    'display_name': pred.get('description', f'{main_text}, {sec_text}'),
                    'place_id': place_id,
                    'lat': None,
                    'lng': None,
                }
            )
        return results

    def place_details(self, place_id, session_token=''):
        if not place_id or not self.api_key:
            return None
        query_params = {
            'place_id': place_id,
            'fields': 'name,formatted_address,geometry',
            'key': self.api_key,
        }
        if session_token:
            query_params['sessiontoken'] = session_token

        url = f'https://maps.googleapis.com/maps/api/place/details/json?{urllib.parse.urlencode(query_params)}'
        try:
            with urllib.request.urlopen(url, timeout=GOOGLE_HTTP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if data.get('status') != 'OK':
                return None
            result = data.get('result') or {}
            loc = result.get('geometry', {}).get('location', {})
            lat = round(float(loc['lat']), 6)
            lng = round(float(loc['lng']), 6)
            formatted = result.get('formatted_address') or ''
            name = result.get('name') or (formatted.split(',')[0].strip() if formatted else 'Selected Location')
            return {
                'name': name,
                'address': formatted or 'India',
                'display_name': f'{name}, {formatted}' if formatted and name not in formatted else (formatted or name),
                'place_id': place_id,
                'lat': lat,
                'lng': lng,
            }
        except (urllib.error.URLError, KeyError, TypeError, ValueError, TimeoutError):
            return None

    def reverse(self, lat, lng):
        if not self.api_key:
            return OSMProvider().reverse(lat, lng)
        params = urllib.parse.urlencode(
            {'latlng': f'{float(lat):.6f},{float(lng):.6f}', 'key': self.api_key}
        )
        url = f'https://maps.googleapis.com/maps/api/geocode/json?{params}'
        try:
            with urllib.request.urlopen(url, timeout=GOOGLE_HTTP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if data.get('status') != 'OK':
                return OSMProvider().reverse(lat, lng)
            first = (data.get('results') or [None])[0]
            if not first:
                return OSMProvider().reverse(lat, lng)
            formatted = first.get('formatted_address', '')
            parts = [p.strip() for p in formatted.split(',') if p.strip()]
            name = parts[0] if parts else 'Pinned Location'
            address = ', '.join(parts[1:]) if len(parts) > 1 else 'India'
            return {
                'name': name,
                'address': address,
                'display_name': formatted,
                'lat': round(float(lat), 6),
                'lng': round(float(lng), 6),
            }
        except (urllib.error.URLError, TimeoutError, ValueError):
            return OSMProvider().reverse(lat, lng)

    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        o_lat, o_lng = float(origin_lat), float(origin_lng)
        d_lat, d_lng = float(dest_lat), float(dest_lng)

        if math.isclose(o_lat, d_lat, abs_tol=1e-4) and math.isclose(o_lng, d_lng, abs_tol=1e-4):
            return None

        cached = get_cached_distance(o_lat, o_lng, d_lat, d_lng)
        if cached:
            return cached

        if not self.api_key:
            return estimate_road_distance(o_lat, o_lng, d_lat, d_lng)

        params = urllib.parse.urlencode(
            {
                'origins': f'{o_lat:.6f},{o_lng:.6f}',
                'destinations': f'{d_lat:.6f},{d_lng:.6f}',
                'mode': 'driving',
                'region': 'in',
                'key': self.api_key,
            }
        )
        url = f'https://maps.googleapis.com/maps/api/distancematrix/json?{params}'
        try:
            with urllib.request.urlopen(url, timeout=GOOGLE_HTTP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            elem = data['rows'][0]['elements'][0]
            if data.get('status') != 'OK' or elem.get('status') != 'OK':
                return estimate_road_distance(o_lat, o_lng, d_lat, d_lng)
            dist_km = round(float(elem['distance']['value']) / 1000.0, 1)
            dur_mins = max(1, int(round(float(elem['duration']['value']) / 60.0)))
            save_cached_distance(o_lat, o_lng, d_lat, d_lng, dist_km, dur_mins)
            return {
                'distance_km': dist_km,
                'duration_minutes': dur_mins,
                'duration_text': format_duration(dur_mins),
                'cached': False,
            }
        except (urllib.error.URLError, KeyError, IndexError, TypeError, ValueError, TimeoutError):
            return estimate_road_distance(o_lat, o_lng, d_lat, d_lng)


class OlaMapsProvider(BaseMapsProvider):
    """Placeholder for Ola Maps Places/Routing provider."""

    def __init__(self, api_key=''):
        self.api_key = api_key

    def autocomplete(self, query, session_token=''):
        raise NotImplementedError('Configure Ola Maps API client when MAPS_PROVIDER=ola.')

    def reverse(self, lat, lng):
        raise NotImplementedError('Configure Ola Maps Reverse Geocoding client when MAPS_PROVIDER=ola.')

    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        raise NotImplementedError('Configure Ola Maps Routing client when MAPS_PROVIDER=ola.')

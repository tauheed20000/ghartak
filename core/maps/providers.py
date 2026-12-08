from .base import BaseMapsProvider


class GoogleMapsProvider(BaseMapsProvider):
    """Placeholder for Google Maps Places/Distance Matrix provider."""

    def __init__(self, api_key=''):
        self.api_key = api_key

    def autocomplete(self, query):
        raise NotImplementedError('Configure Google Maps API client when MAPS_PROVIDER=google.')

    def reverse(self, lat, lng):
        raise NotImplementedError('Configure Google Maps Geocoding client when MAPS_PROVIDER=google.')

    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        raise NotImplementedError('Configure Google Distance Matrix client when MAPS_PROVIDER=google.')


class OlaMapsProvider(BaseMapsProvider):
    """Placeholder for Ola Maps Places/Routing provider."""

    def __init__(self, api_key=''):
        self.api_key = api_key

    def autocomplete(self, query):
        raise NotImplementedError('Configure Ola Maps API client when MAPS_PROVIDER=ola.')

    def reverse(self, lat, lng):
        raise NotImplementedError('Configure Ola Maps Reverse Geocoding client when MAPS_PROVIDER=ola.')

    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        raise NotImplementedError('Configure Ola Maps Routing client when MAPS_PROVIDER=ola.')

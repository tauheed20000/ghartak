from django.conf import settings

from .osm import OSMProvider
from .providers import GoogleMapsProvider, OlaMapsProvider


def get_maps_provider():
    """Return active maps provider configured via MAPS_PROVIDER in .env."""
    provider_name = getattr(settings, 'MAPS_PROVIDER', 'osm').lower()
    if provider_name == 'google':
        return GoogleMapsProvider(api_key=getattr(settings, 'MAPS_API_KEY', ''))
    if provider_name == 'ola':
        return OlaMapsProvider(api_key=getattr(settings, 'MAPS_API_KEY', ''))
    return OSMProvider()

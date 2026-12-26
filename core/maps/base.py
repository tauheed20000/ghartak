from abc import ABC, abstractmethod


class BaseMapsProvider(ABC):
    """Unified interface for location autocomplete, reverse geocoding, and driving distance."""

    @abstractmethod
    def autocomplete(self, query, session_token=''):
        """Return up to 5 location suggestions: [{name, address, lat, lng, display_name, place_id?}]."""

    def place_details(self, place_id, session_token=''):
        """Resolve a place_id into {name, address, lat, lng, display_name}, or None."""
        return None

    @abstractmethod
    def reverse(self, lat, lng):
        """Return {name, address, lat, lng, display_name} for coordinates, or None."""

    @abstractmethod
    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        """Return {distance_km, duration_minutes, duration_text, cached} or None."""

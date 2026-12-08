from abc import ABC, abstractmethod


class BaseMapsProvider(ABC):
    """Unified interface for location autocomplete, reverse geocoding, and driving distance."""

    @abstractmethod
    def autocomplete(self, query):
        """Return up to 5 location suggestions: [{name, address, lat, lng, display_name}]."""

    @abstractmethod
    def reverse(self, lat, lng):
        """Return {name, address, lat, lng, display_name} for coordinates, or None."""

    @abstractmethod
    def distance(self, origin_lat, origin_lng, dest_lat, dest_lng):
        """Return {distance_km, duration_minutes, duration_text, cached} or None."""

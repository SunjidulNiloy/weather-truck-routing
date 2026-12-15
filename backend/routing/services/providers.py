"""Pick real or synthetic (DEMO_MODE) providers."""

from __future__ import annotations

from functools import lru_cache

from django.conf import settings


@lru_cache(maxsize=1)
def routing_provider():
    if settings.DEMO_MODE:
        from .fake import FakeRouting

        return FakeRouting()
    from .routing import OsrmRouting

    return OsrmRouting()


@lru_cache(maxsize=1)
def weather_provider():
    if settings.DEMO_MODE:
        from .fake import FakeWeather

        return FakeWeather()
    from .weather import OpenMeteoWeather

    return OpenMeteoWeather()


@lru_cache(maxsize=1)
def geocoder():
    if settings.DEMO_MODE:
        from .fake import FakeGeocoder

        return FakeGeocoder()
    from .geocoding import PhotonGeocoder

    return PhotonGeocoder()


def reset() -> None:
    routing_provider.cache_clear()
    weather_provider.cache_clear()
    geocoder.cache_clear()

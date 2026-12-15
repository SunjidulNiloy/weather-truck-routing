"""IANA time zone at a point, so trip times can be shown in local time.

A US route can cross four time zones, and the person planning it may be
anywhere, so times are entered and shown in the origin's local time rather
than the browser's. timezonefinder works offline from bundled boundary data.
"""

from __future__ import annotations

from functools import lru_cache

from timezonefinder import TimezoneFinder


@lru_cache(maxsize=1)
def _finder() -> TimezoneFinder:
    return TimezoneFinder()


@lru_cache(maxsize=4096)
def tz_at(lat: float, lon: float) -> str:
    """Time zone name such as 'America/Chicago'; 'UTC' where none is known (open sea)."""
    return _finder().timezone_at(lat=lat, lng=lon) or "UTC"

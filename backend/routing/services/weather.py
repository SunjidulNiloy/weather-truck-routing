"""Hourly forecasts from Open-Meteo (free, no key) with a per-location cache.

Many checkpoints and heatmap cells fall in the same few kilometres, so
locations are snapped to a 0.05 degree grid (about 3-5 km, close to the
weather models' own resolution) and each snapped cell is fetched once per
date range. Multi-location requests keep the number of HTTP calls small.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from django.conf import settings
from django.core.cache import cache

from ..domain.geo import LatLon
from ..domain.weather import WeatherSeries
from .http import UpstreamError, get_json

log = logging.getLogger(__name__)

SNAP_DEG = 0.05
CHUNK = 80
HOURLY_VARS = "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall,temperature_2m"

# Conversions to the risk table's units (mph, inches per hour, Fahrenheit).
_TO_MPH = {"mp/h": 1.0, "mph": 1.0, "km/h": 0.621371, "m/s": 2.236936, "kn": 1.150779}
_TO_INCH = {"inch": 1.0, "in": 1.0, "mm": 1 / 25.4, "cm": 1 / 2.54}


def snap(p: LatLon) -> LatLon:
    return (round(round(p[0] / SNAP_DEG) * SNAP_DEG, 4), round(round(p[1] / SNAP_DEG) * SNAP_DEG, 4))


def _convert(values: list, factor: float) -> list:
    return [None if v is None else v * factor for v in values]


def parse_location(payload: dict) -> WeatherSeries:
    """Turn one Open-Meteo location object into a WeatherSeries in table units."""
    hourly = payload.get("hourly") or {}
    units = payload.get("hourly_units") or {}
    times = hourly.get("time")
    if not times:
        raise UpstreamError("Open-Meteo", "response had no hourly data")

    def series(name: str, table: dict[str, float], default_unit: str) -> list:
        values = hourly.get(name)
        if values is None:
            return [None] * len(times)
        unit = units.get(name, default_unit)
        if unit not in table:
            raise UpstreamError("Open-Meteo", f"unexpected unit '{unit}' for {name}")
        return _convert(values, table[unit])

    rain = series("rain", _TO_INCH, "inch")
    showers = series("showers", _TO_INCH, "inch")
    temp = hourly.get("temperature_2m") or [None] * len(times)
    if units.get("temperature_2m", "°F") in ("°C", "C"):
        temp = [None if v is None else v * 9 / 5 + 32 for v in temp]
    return WeatherSeries(
        times=[int(t) for t in times],
        wind_mph=series("wind_speed_10m", _TO_MPH, "mp/h"),
        gust_mph=series("wind_gusts_10m", _TO_MPH, "mp/h"),
        # Open-Meteo splits liquid precipitation into stratiform rain and
        # convective showers; for driving both count as rain.
        rain_in=[(r or 0.0) + (s or 0.0) for r, s in zip(rain, showers)],
        snow_in=[v or 0.0 for v in series("snowfall", _TO_INCH, "cm")],
        temperature_f=temp,
    )


class OpenMeteoWeather:
    def __init__(self) -> None:
        self.url = settings.OPEN_METEO_URL
        self.api_key = settings.OPEN_METEO_API_KEY

    def _fetch_chunk(self, cells: Sequence[LatLon], start: date, end: date) -> list[WeatherSeries]:
        params = {
            "latitude": ",".join(f"{c[0]:.4f}" for c in cells),
            "longitude": ",".join(f"{c[1]:.4f}" for c in cells),
            "hourly": HOURLY_VARS,
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "temperature_unit": "fahrenheit",
            "timeformat": "unixtime",
            "timezone": "GMT",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),
        }
        if self.api_key:
            params["apikey"] = self.api_key
        data = get_json("Open-Meteo", self.url, params)
        items = data if isinstance(data, list) else [data]
        if len(items) != len(cells):
            raise UpstreamError("Open-Meteo", "returned a different number of locations than requested")
        return [parse_location(item) for item in items]

    def series_for(self, points: Sequence[LatLon], start: date, end: date) -> list[WeatherSeries]:
        """One series per input point (points sharing a snapped cell share data)."""
        cells = [snap(p) for p in points]
        unique = list(dict.fromkeys(cells))
        found: dict[LatLon, WeatherSeries] = {}
        missing: list[LatLon] = []
        for cell in unique:
            hit = cache.get(self._key(cell, start, end))
            if hit is None:
                missing.append(cell)
            else:
                found[cell] = hit

        chunks = [missing[i : i + CHUNK] for i in range(0, len(missing), CHUNK)]
        if chunks:
            log.info("Open-Meteo: %d cells cached, fetching %d in %d calls", len(found), len(missing), len(chunks))
            with ThreadPoolExecutor(max_workers=4) as pool:
                for chunk, result in zip(chunks, pool.map(lambda c: self._fetch_chunk(c, start, end), chunks)):
                    for cell, ser in zip(chunk, result):
                        found[cell] = ser
                        cache.set(self._key(cell, start, end), ser, settings.WEATHER_CACHE_SECONDS)
        return [found[c] for c in cells]

    @staticmethod
    def _key(cell: LatLon, start: date, end: date) -> str:
        return f"om:{cell[0]:.4f}:{cell[1]:.4f}:{start.isoformat()}:{end.isoformat()}"

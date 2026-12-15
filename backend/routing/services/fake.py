"""Deterministic synthetic providers for DEMO_MODE and tests.

They let the whole app run with no network: three plausible-looking routes
between any two points, and a weather field of storm cells drifting east so
the risk logic and the heatmap have something to show. Nothing here is real
weather; the UI labels demo results.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from ..domain.geo import METERS_PER_MILE, LatLon, haversine_m
from ..domain.route import Route
from ..domain.weather import WeatherSeries
from .geocoding import Place, parse_latlon

CITIES = {
    "Albuquerque, NM": (35.0844, -106.6504),
    "Atlanta, GA": (33.749, -84.388),
    "Billings, MT": (45.7833, -108.5007),
    "Boise, ID": (43.615, -116.2023),
    "Charlotte, NC": (35.2271, -80.8431),
    "Cheyenne, WY": (41.14, -104.8202),
    "Chicago, IL": (41.8781, -87.6298),
    "Cincinnati, OH": (39.1031, -84.512),
    "Columbus, OH": (39.9612, -82.9988),
    "Dallas, TX": (32.7767, -96.797),
    "Denver, CO": (39.7392, -104.9903),
    "Detroit, MI": (42.3314, -83.0458),
    "El Paso, TX": (31.7619, -106.485),
    "Fargo, ND": (46.8772, -96.7898),
    "Houston, TX": (29.7604, -95.3698),
    "Indianapolis, IN": (39.7684, -86.1581),
    "Jacksonville, FL": (30.3322, -81.6557),
    "Kansas City, MO": (39.0997, -94.5786),
    "Las Vegas, NV": (36.1699, -115.1398),
    "Little Rock, AR": (34.7465, -92.2896),
    "Los Angeles, CA": (34.0522, -118.2437),
    "Louisville, KY": (38.2527, -85.7585),
    "Memphis, TN": (35.1495, -90.049),
    "Miami, FL": (25.7617, -80.1918),
    "Milwaukee, WI": (43.0389, -87.9065),
    "Minneapolis, MN": (44.9778, -93.265),
    "Nashville, TN": (36.1627, -86.7816),
    "New York, NY": (40.7128, -74.006),
    "Oklahoma City, OK": (35.4676, -97.5164),
    "Omaha, NE": (41.2565, -95.9345),
    "Philadelphia, PA": (39.9526, -75.1652),
    "Phoenix, AZ": (33.4484, -112.074),
    "Pittsburgh, PA": (40.4406, -79.9959),
    "Portland, OR": (45.5152, -122.6784),
    "Sacramento, CA": (38.5816, -121.4944),
    "Salt Lake City, UT": (40.7608, -111.891),
    "San Antonio, TX": (29.4241, -98.4936),
    "San Francisco, CA": (37.7749, -122.4194),
    "Seattle, WA": (47.6062, -122.3321),
    "St. Louis, MO": (38.627, -90.1994),
}


class FakeGeocoder:
    def search(self, text: str, limit: int = 6) -> list[Place]:
        direct = parse_latlon(text)
        if direct:
            return [direct]
        q = text.strip().lower()
        if not q:
            return []
        hits = [Place(name, lat, lon) for name, (lat, lon) in CITIES.items() if q in name.lower()]
        hits.sort(key=lambda p: (not p.label.lower().startswith(q), p.label))
        return hits[:limit]


class FakeRouting:
    """Three gently curving 'roads': direct, bowed one way, bowed the other."""

    PROFILES = (  # (bow as a share of trip length, average speed mph, name)
        (0.0, 60.0, "Demo Direct Highway"),
        (0.12, 63.0, "Demo Bypass East"),
        (-0.16, 58.0, "Demo Bypass West"),
    )

    def routes(self, origin: LatLon, destination: LatLon) -> list[Route]:
        total = haversine_m(origin, destination)
        n = max(20, int(total / 2000))
        kx = math.cos(math.radians((origin[0] + destination[0]) / 2))
        dx, dy = (destination[1] - origin[1]) * kx, destination[0] - origin[0]
        length = math.hypot(dx, dy) or 1.0
        px, py = -dy / length, dx / length
        out = []
        for bow, mph, name in self.PROFILES:
            coords = []
            for i in range(n + 1):
                t = i / n
                off = bow * length * math.sin(math.pi * t) + 0.01 * length * math.sin(9 * math.pi * t)
                lat = origin[0] + dy * t + py * off
                lon = origin[1] + (dx * t + px * off) / kx
                coords.append((lat, lon))
            speed = mph * METERS_PER_MILE / 3600
            durations = [haversine_m(coords[i], coords[i + 1]) / speed for i in range(n)]
            out.append(Route(coords=coords, segment_durations_s=durations, summary=name))
        return out


def _storm_intensity(lat: float, lon: float, t_hours: float) -> float:
    """0..1 intensity from a lattice of storm cells drifting east at ~0.5 deg/h."""
    lon_shift = lon - 0.5 * t_hours
    cell_lon = 7.0 * round(lon_shift / 7.0)
    cell_lat = 5.0 * round((lat - 2.0 * math.sin(lon_shift / 9.0)) / 5.0) + 2.0 * math.sin(lon_shift / 9.0)
    d2 = ((lon_shift - cell_lon) * math.cos(math.radians(lat))) ** 2 + (lat - cell_lat) ** 2
    strength = 0.55 + 0.45 * math.sin(cell_lon * 1.3 + cell_lat * 0.7)  # cells differ in strength
    return strength * math.exp(-d2 / 1.8)


class FakeWeather:
    def series_for(self, points: Sequence[LatLon], start: date, end: date) -> list[WeatherSeries]:
        t0 = datetime.combine(start, time(0), tzinfo=UTC)
        hours = int((end - start).days + 1) * 24
        times = [int((t0 + timedelta(hours=h)).timestamp()) for h in range(hours)]
        epoch_h = int(t0.timestamp()) / 3600
        out = []
        for lat, lon in points:
            wind, gust, rain, snow, temp = [], [], [], [], []
            for h in range(hours):
                k = _storm_intensity(lat, lon, epoch_h + h)
                w = 8 + 56 * k
                cold = lat > 41
                wind.append(round(w, 1))
                gust.append(round(w * 1.35, 1))
                rain.append(0.0 if cold else round(max(0.0, 1.2 * k - 0.15), 3))
                snow.append(round(max(0.0, 3.4 * k - 0.4), 2) if cold else 0.0)
                temp.append(round(40 + (45 - lat) * 1.5 + 10 * math.sin(2 * math.pi * (h % 24) / 24), 1))
            out.append(WeatherSeries(times, wind, gust, rain, snow, temp))
        return out

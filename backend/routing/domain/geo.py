"""Small, dependency-free geometry helpers. Coordinates are (lat, lon) degrees."""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_M = 6_371_008.8
METERS_PER_MILE = 1609.344


def haversine_m(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def cumulative_distances(coords: Sequence[LatLon]) -> list[float]:
    """Distance in metres from the first point to every point."""
    out = [0.0]
    for i in range(1, len(coords)):
        out.append(out[-1] + haversine_m(coords[i - 1], coords[i]))
    return out


def interpolate_along(coords: Sequence[LatLon], cum: Sequence[float], distance_m: float) -> LatLon:
    """Point at `distance_m` along the polyline (clamped to its ends)."""
    if distance_m <= 0:
        return coords[0]
    if distance_m >= cum[-1]:
        return coords[-1]
    i = bisect.bisect_right(cum, distance_m) - 1
    seg = cum[i + 1] - cum[i]
    t = 0.0 if seg == 0 else (distance_m - cum[i]) / seg
    (la1, lo1), (la2, lo2) = coords[i], coords[i + 1]
    return (la1 + (la2 - la1) * t, lo1 + (lo2 - lo1) * t)


def interpolate_series(xs: Sequence[float], ys: Sequence[float], x: float) -> float:
    """Piecewise-linear y(x) for increasing xs (clamped)."""
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = bisect.bisect_right(xs, x) - 1
    span = xs[i + 1] - xs[i]
    t = 0.0 if span == 0 else (x - xs[i]) / span
    return ys[i] + (ys[i + 1] - ys[i]) * t


def simplify(coords: Sequence[LatLon], tolerance_deg: float) -> list[LatLon]:
    """Douglas-Peucker in plain degrees; good enough for drawing a route."""
    n = len(coords)
    if n < 3:
        return list(coords)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        (ay, ax), (by, bx) = coords[start], coords[end]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best_i, best_d = -1, tol2
        for i in range(start + 1, end):
            py, px = coords[i]
            if seg2 == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d = (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2
            if d > best_d:
                best_i, best_d = i, d
        if best_i != -1:
            keep[best_i] = True
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [c for c, k in zip(coords, keep) if k]


def resample(coords: Sequence[LatLon], step_m: float) -> list[LatLon]:
    """Points every `step_m` along the line, plus the last point."""
    cum = cumulative_distances(coords)
    if cum[-1] == 0:
        return [coords[0]]
    out = []
    d = 0.0
    while d < cum[-1]:
        out.append(interpolate_along(coords, cum, d))
        d += step_m
    out.append(coords[-1])
    return out


# --- Web Mercator helpers (used for the heatmap grid) -------------------------


def mercator_y(lat: float) -> float:
    """Mercator y expressed in 'degrees' so that x (= lon) and y share units."""
    lat = max(-85.0, min(85.0, lat))
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def inverse_mercator_y(y: float) -> float:
    return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)

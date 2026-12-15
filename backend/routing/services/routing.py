"""Route options from OSRM (public demo server by default, no key).

OSRM's `alternatives` often returns fewer than three routes on long trips, so
the remaining options are found by forcing the route through a via point
offset to either side of the fastest route. Candidates that mostly overlap a
route we already have, or that are far slower, are discarded.
"""

from __future__ import annotations

import logging
import math
import re

from django.conf import settings

from ..domain.geo import METERS_PER_MILE, LatLon, cumulative_distances, interpolate_along, resample
from ..domain.route import Route
from .http import UpstreamError, get_json

log = logging.getLogger(__name__)

WANTED = 3
MAX_SLOWDOWN = 1.6  # discard options more than 60% slower than the fastest
MAX_OVERLAP = 0.8  # discard options sharing more than 80% of their length with another


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    """Decode an encoded polyline (Google's algorithm; OSRM's polyline6 uses precision 6)."""
    coords: list[LatLon] = []
    factor = 10**precision
    index = lat = lon = 0
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                b = ord(encoded[index]) - 63
                index += 1
                result |= (b & 0x1F) << shift
                shift += 5
                if b < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lat / factor, lon / factor))
    return coords


def road_summary(legs: list[dict], limit: int = 3) -> str:
    """Main roads of a route, from OSRM's per-leg summaries ("I 80, I 76").

    OSRM separates road names with commas and sometimes semicolons ("I 30; US 67"),
    and repeats names across legs, so both are split and each road is kept once.
    """
    names: list[str] = []
    for leg in legs:
        for name in re.split(r"[,;]", leg.get("summary") or ""):
            name = " ".join(name.split())
            if name and name not in names:
                names.append(name)
    return ", ".join(names[:limit])


def parse_osrm_route(item: dict) -> Route:
    """OSRM route (geometries=polyline6 or geojson, annotations=duration) -> Route."""
    geometry = item["geometry"]
    if isinstance(geometry, str):
        coords = decode_polyline(geometry, 6)
    else:
        coords = [(lat, lon) for lon, lat in geometry["coordinates"]]
    durations: list[float] = []
    for leg in item["legs"]:
        durations.extend(leg["annotation"]["duration"])
    # Consecutive legs share their joining point in the geometry, so the
    # annotations already line up with the geometry's segments.
    if len(durations) != len(coords) - 1:
        raise UpstreamError("OSRM", "route annotations do not match its geometry")
    return Route(coords=coords, segment_durations_s=durations, summary=road_summary(item["legs"]))


def overlap_fraction(candidate: Route, other: Route, tolerance_m: float = 800) -> float:
    """Share of `candidate`'s length that lies within `tolerance_m` of `other`."""
    cell = tolerance_m / 111_000  # degrees, a coarse spatial hash
    occupied: set[tuple[int, int]] = set()
    for lat, lon in resample(other.coords, tolerance_m / 2):
        occupied.add((int(lat // cell), int(lon // cell)))
    pts = resample(candidate.coords, 2 * METERS_PER_MILE)
    near = 0
    for lat, lon in pts:
        i, j = int(lat // cell), int(lon // cell)
        if any((i + di, j + dj) in occupied for di in (-1, 0, 1) for dj in (-1, 0, 1)):
            near += 1
    return near / len(pts)


def via_points(base: Route, fraction: float) -> list[LatLon]:
    """Two points either side of the base route's midpoint, offset perpendicular
    to the origin-destination line by `fraction` of the straight-line distance."""
    o, d = base.coords[0], base.coords[-1]
    cum = cumulative_distances(base.coords)
    mid = interpolate_along(base.coords, cum, cum[-1] / 2)
    kx = math.cos(math.radians(mid[0]))
    dx, dy = (d[1] - o[1]) * kx, d[0] - o[0]
    norm = math.hypot(dx, dy) or 1.0
    px, py = -dy / norm, dx / norm  # unit perpendicular in local-flat degrees
    span = math.hypot(dx, dy) * fraction
    return [(mid[0] + py * span * s, mid[1] + px * span * s / kx) for s in (1, -1)]


class OsrmRouting:
    def __init__(self) -> None:
        self.base = settings.OSRM_BASE_URL.rstrip("/")

    def _request(self, points: list[LatLon], alternatives: bool) -> list[Route]:
        path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in points)
        # Steps are only requested because OSRM names a route's main roads
        # (its leg summaries) only when they are; polyline6 keeps that small.
        params = {
            "overview": "full",
            "geometries": "polyline6",
            "annotations": "duration",
            "steps": "true",
            "alternatives": "3" if alternatives else "false",
        }
        data = get_json("OSRM", f"{self.base}/route/v1/driving/{path}", params)
        if not isinstance(data, dict) or data.get("code") != "Ok":
            code = data.get("code") if isinstance(data, dict) else None
            if code in ("NoRoute", "NoSegment"):
                raise NoRouteError("No drivable route was found between these places.")
            raise UpstreamError("OSRM", (data.get("message") if isinstance(data, dict) else None) or "routing failed")
        return [parse_osrm_route(r) for r in data["routes"]]

    def routes(self, origin: LatLon, destination: LatLon) -> list[Route]:
        options = self._request([origin, destination], alternatives=True)
        if not options:
            raise NoRouteError("No drivable route was found between these places.")
        fastest = min(sum(r.segment_durations_s) for r in options)
        for fraction in (0.15, 0.3):
            if len(options) >= WANTED:
                break
            for via in via_points(options[0], fraction):
                if len(options) >= WANTED:
                    break
                try:
                    found = self._request([origin, via, destination], alternatives=False)
                except (UpstreamError, NoRouteError) as exc:
                    log.info("Via-point alternative skipped: %s", exc)
                    continue
                for cand in found:
                    if sum(cand.segment_durations_s) > MAX_SLOWDOWN * fastest:
                        continue
                    if any(overlap_fraction(cand, r) > MAX_OVERLAP for r in options):
                        continue
                    options.append(cand)
        return options[:WANTED]


class NoRouteError(Exception):
    pass

"""Weather heatmap along the trip corridor, for every hour from 0 to 48.

The corridor is every grid cell whose centre lies within
HEATMAP_CORRIDOR_MILES of any route. The grid is regular in Web Mercator
(the map's projection), so the browser can paint one pixel per cell into a
small canvas and stretch it over the map as an image without distortion.
All 49 frames are computed at once so the slider never waits on the server.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings

from .domain.geo import LatLon, haversine_m, inverse_mercator_y, mercator_y, resample
from .domain.risk import assess
from .planner import _iso, weather_window
from .services.providers import weather_provider

MILES_PER_MERC_DEG_AT_EQUATOR = 69.17
METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class Grid:
    west: float  # mercator x (= lon)
    north_y: float  # mercator y of the top edge
    cell: float  # cell size in mercator degrees
    cols: int
    rows: int
    cells: list[int]  # flat indices (row * cols + col) inside the corridor

    def center(self, idx: int) -> LatLon:
        r, c = divmod(idx, self.cols)
        x = self.west + (c + 0.5) * self.cell
        y = self.north_y - (r + 0.5) * self.cell
        return (inverse_mercator_y(y), x)

    def bounds(self) -> dict:
        return {
            "west": self.west,
            "east": self.west + self.cols * self.cell,
            "north": inverse_mercator_y(self.north_y),
            "south": inverse_mercator_y(self.north_y - self.rows * self.cell),
        }


def corridor_grid(lines: Sequence[Sequence[LatLon]], corridor_miles: float, max_cells: int) -> Grid:
    pts = [p for line in lines for p in resample(line, 5 * METERS_PER_MILE)]
    if not pts:
        raise ValueError("No route geometry")
    lat_mid = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    miles_per_deg = MILES_PER_MERC_DEG_AT_EQUATOR * math.cos(math.radians(lat_mid))
    pad = corridor_miles / miles_per_deg
    xs = [p[1] for p in pts]
    ys = [mercator_y(p[0]) for p in pts]
    x0, x1 = min(xs) - pad, max(xs) + pad
    y0, y1 = min(ys) - pad, max(ys) + pad

    # Spatial hash of route points, bucket size = corridor width.
    bucket = pad
    buckets: dict[tuple[int, int], list[LatLon]] = {}
    for p, x, y in zip(pts, xs, ys):
        buckets.setdefault((int(x // bucket), int(y // bucket)), []).append(p)
    limit2 = corridor_miles**2
    kx = math.cos(math.radians(lat_mid))

    def in_corridor(lat: float, x: float, y: float) -> bool:
        # Local flat-earth distance is accurate to well under 1% at 40 miles.
        bx, by = int(x // bucket), int(y // bucket)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for plat, plon in buckets.get((bx + dx, by + dy), ()):
                    ex = (x - plon) * kx * 69.17
                    ey = (lat - plat) * 69.17
                    if ex * ex + ey * ey <= limit2:
                        return True
        return False

    # Start near the cell size that fits the budget, then grow until it does.
    longest = max(sum(haversine_m(a, b) for a, b in zip(line, line[1:])) for line in lines) / METERS_PER_MILE
    cell_miles = max(6.0, 0.9 * math.sqrt(longest * 2 * corridor_miles * 1.3 / max_cells))
    while True:
        cell = cell_miles / miles_per_deg
        cols = max(1, math.ceil((x1 - x0) / cell))
        rows = max(1, math.ceil((y1 - y0) / cell))
        cells = []
        for r in range(rows):
            y = y1 - (r + 0.5) * cell
            lat = inverse_mercator_y(y)
            for c in range(cols):
                x = x0 + (c + 0.5) * cell
                if in_corridor(lat, x, y):
                    cells.append(r * cols + c)
        if len(cells) <= max_cells:
            return Grid(x0, y1, cell, cols, rows, cells)
        cell_miles *= 1.2


def build_heatmap(lines: Sequence[Sequence[LatLon]], departure: datetime, load_lb: float, hours: int = 48) -> dict:
    grid = corridor_grid(lines, settings.HEATMAP_CORRIDOR_MILES, settings.HEATMAP_MAX_CELLS)
    centers = [grid.center(i) for i in grid.cells]
    frames_at = [departure + timedelta(hours=h) for h in range(hours + 1)]
    start, end = weather_window(departure, frames_at[-1])
    series = weather_provider().series_for(centers, start, end)

    risk, wind, rain, snow = [], [], [], []
    for t in frames_at:
        ts = t.timestamp()
        r_row, w_row, ra_row, s_row = [], [], [], []
        for ser in series:
            sample = ser.sample(ts)
            if sample is None:
                r_row.append(-1)
                w_row.append(None)
                ra_row.append(None)
                s_row.append(None)
                continue
            r_row.append(int(assess(sample, load_lb).level))
            w_row.append(round(sample.wind_mph))
            ra_row.append(round(sample.rain_in_hr, 2))
            s_row.append(round(sample.snow_in_hr, 2))
        risk.append(r_row)
        wind.append(w_row)
        rain.append(ra_row)
        snow.append(s_row)

    b = grid.bounds()
    return {
        "grid": {
            "cols": grid.cols,
            "rows": grid.rows,
            "west": round(b["west"], 5),
            "east": round(b["east"], 5),
            "north": round(b["north"], 5),
            "south": round(b["south"], 5),
            "cell_miles": round(
                grid.cell * MILES_PER_MERC_DEG_AT_EQUATOR * math.cos(math.radians((b["north"] + b["south"]) / 2)), 1
            ),
        },
        "cells": grid.cells,
        "times": [_iso(t) for t in frames_at],
        "layers": {"risk": risk, "wind_mph": wind, "rain_in_hr": rain, "snow_in_hr": snow},
        "load_weight_lb": load_lb,
    }

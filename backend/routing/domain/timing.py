"""Truck travel time along a route: speed cap and Hours-of-Service rest breaks.

The routing API gives car travel times per road segment. A loaded truck is
slower on fast roads, so each segment takes at least `distance / max_speed`.

Driving time is then turned into elapsed (wall-clock) time with a simple
FMCSA Hours-of-Service model, because on multi-day trips the rest stops move
the truck into very different weather:
* a 30-minute break after 8 hours of driving, and
* a 10-hour off-duty reset after 11 hours of driving (which also resets the
  8-hour break clock).
The 14-hour on-duty window and 60/70-hour weekly limits are out of scope.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .geo import METERS_PER_MILE

HOUR = 3600.0
DRIVE_LIMIT_S = 11 * HOUR
BREAK_AFTER_S = 8 * HOUR
BREAK_S = 0.5 * HOUR
RESET_S = 10 * HOUR
CYCLE_ELAPSED_S = DRIVE_LIMIT_S + BREAK_S + RESET_S  # 21.5 h per 11 h of driving


def truck_segment_durations(
    distances_m: Sequence[float], car_durations_s: Sequence[float], max_speed_mph: float
) -> list[float]:
    max_speed_ms = max_speed_mph * METERS_PER_MILE / HOUR
    return [max(t, d / max_speed_ms) for d, t in zip(distances_m, car_durations_s)]


def elapsed_for_drive_time(drive_s: float, hos: bool = True) -> float:
    """Wall-clock seconds since departure when the truck has driven `drive_s`.

    A rest is taken only when more driving remains, so arriving exactly at the
    11-hour mark does not add the 10-hour reset to that arrival.
    """
    if not hos or drive_s <= 0:
        return max(drive_s, 0.0)
    full_cycles = math.ceil(drive_s / DRIVE_LIMIT_S) - 1
    remainder = drive_s - full_cycles * DRIVE_LIMIT_S
    elapsed = full_cycles * CYCLE_ELAPSED_S + remainder
    if remainder > BREAK_AFTER_S:
        elapsed += BREAK_S
    return elapsed


@dataclass(frozen=True)
class RestStop:
    kind: str  # "break" (30 min) | "rest" (10 h)
    drive_s: float  # driving time when the stop starts
    start_elapsed_s: float
    duration_s: float


def rest_stops(total_drive_s: float, hos: bool = True) -> list[RestStop]:
    """Every break/rest taken before arrival (none at the destination itself)."""
    if not hos:
        return []
    stops: list[RestStop] = []
    cycle_start = 0.0
    while cycle_start < total_drive_s:
        brk = cycle_start + BREAK_AFTER_S
        if brk < total_drive_s:
            stops.append(RestStop("break", brk, elapsed_for_drive_time(brk), BREAK_S))
        rst = cycle_start + DRIVE_LIMIT_S
        if rst < total_drive_s:
            stops.append(RestStop("rest", rst, elapsed_for_drive_time(rst), RESET_S))
        cycle_start = rst
    return stops

"""A route, its truck timeline, and the weather checkpoints sampled along it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import timing
from .geo import METERS_PER_MILE, LatLon, cumulative_distances, interpolate_along, interpolate_series


@dataclass(frozen=True)
class Route:
    """A route as returned by a routing provider.

    `coords` is the full-resolution polyline. `segment_durations_s[i]` is the
    car travel time from coords[i] to coords[i+1].
    """

    coords: list[LatLon]
    segment_durations_s: list[float]
    summary: str = ""

    def __post_init__(self) -> None:
        if len(self.coords) < 2:
            raise ValueError("A route needs at least two points")
        if len(self.segment_durations_s) != len(self.coords) - 1:
            raise ValueError("Need one duration per polyline segment")


@dataclass
class Timeline:
    """Distance <-> driving time <-> wall-clock time along one route."""

    coords: list[LatLon]
    cum_m: list[float]
    cum_drive_s: list[float]
    departure: datetime
    hos: bool = True

    @classmethod
    def build(cls, route: Route, departure: datetime, max_speed_mph: float, hos: bool = True) -> Timeline:
        cum_m = cumulative_distances(route.coords)
        seg_m = [cum_m[i + 1] - cum_m[i] for i in range(len(cum_m) - 1)]
        seg_s = timing.truck_segment_durations(seg_m, route.segment_durations_s, max_speed_mph)
        cum_s = [0.0]
        for s in seg_s:
            cum_s.append(cum_s[-1] + s)
        return cls(list(route.coords), cum_m, cum_s, departure, hos)

    @property
    def distance_m(self) -> float:
        return self.cum_m[-1]

    @property
    def drive_s(self) -> float:
        return self.cum_drive_s[-1]

    @property
    def elapsed_s(self) -> float:
        return timing.elapsed_for_drive_time(self.drive_s, self.hos)

    def point_at(self, distance_m: float) -> LatLon:
        return interpolate_along(self.coords, self.cum_m, distance_m)

    def drive_s_at(self, distance_m: float) -> float:
        return interpolate_series(self.cum_m, self.cum_drive_s, distance_m)

    def distance_at_drive_s(self, drive_s: float) -> float:
        return interpolate_series(self.cum_drive_s, self.cum_m, drive_s)

    def elapsed_at(self, distance_m: float) -> float:
        return timing.elapsed_for_drive_time(self.drive_s_at(distance_m), self.hos)

    def eta_at(self, distance_m: float) -> datetime:
        return self.departure + timedelta(seconds=self.elapsed_at(distance_m))

    def rest_stops(self) -> list[timing.RestStop]:
        return timing.rest_stops(self.drive_s, self.hos)

    def position_track(self, step_m: float) -> list[tuple[float, LatLon]]:
        """(elapsed_s, point) every `step_m`, with explicit stationary rest periods.

        Lets the UI place the truck at any slider time by linear interpolation.
        """
        marks = {0.0, self.distance_m}
        d = step_m
        while d < self.distance_m:
            marks.add(d)
            d += step_m
        track: list[tuple[float, LatLon]] = [(self.elapsed_at(m), self.point_at(m)) for m in sorted(marks)]
        for stop in self.rest_stops():
            at = self.distance_at_drive_s(stop.drive_s)
            p = self.point_at(at)
            track.append((stop.start_elapsed_s, p))
            track.append((stop.start_elapsed_s + stop.duration_s, p))
        track.sort(key=lambda item: item[0])
        return track


@dataclass(frozen=True)
class Checkpoint:
    index: int
    distance_m: float
    point: LatLon
    elapsed_s: float
    eta: datetime
    segment_start_m: float
    segment_end_m: float

    @property
    def mile(self) -> float:
        return self.distance_m / METERS_PER_MILE

    @property
    def segment_miles(self) -> float:
        return (self.segment_end_m - self.segment_start_m) / METERS_PER_MILE


def checkpoint_distances(total_m: float, interval_miles: float) -> list[float]:
    """0, interval, 2*interval, ... and always the destination."""
    if interval_miles <= 0:
        raise ValueError("interval must be positive")
    step = interval_miles * METERS_PER_MILE
    out = [0.0]
    d = step
    while d < total_m - 1e-6:
        out.append(d)
        d += step
    if total_m > 0:
        out.append(total_m)
    return out


def build_checkpoints(timeline: Timeline, interval_miles: float) -> list[Checkpoint]:
    """Weather checkpoints. Each one stands for the stretch of road from halfway
    back to the previous checkpoint to halfway on to the next one, so the
    segments tile the whole route exactly once."""
    ds = checkpoint_distances(timeline.distance_m, interval_miles)
    out = []
    for i, d in enumerate(ds):
        start = 0.0 if i == 0 else (ds[i - 1] + d) / 2
        end = timeline.distance_m if i == len(ds) - 1 else (d + ds[i + 1]) / 2
        out.append(
            Checkpoint(
                index=i,
                distance_m=d,
                point=timeline.point_at(d),
                elapsed_s=timeline.elapsed_at(d),
                eta=timeline.eta_at(d),
                segment_start_m=start,
                segment_end_m=end,
            )
        )
    return out

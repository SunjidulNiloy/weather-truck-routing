from datetime import UTC, datetime, timedelta

import pytest

from routing.domain import timing
from routing.domain.geo import METERS_PER_MILE, haversine_m
from routing.domain.route import Route, Timeline, build_checkpoints, checkpoint_distances

DEP = datetime(2026, 12, 15, 6, 0, tzinfo=UTC)
H = 3600


def straight_route(miles: float, mph: float, n: int = 200) -> Route:
    """A north-south line of the given length driven at a constant car speed."""
    lat_span = miles * METERS_PER_MILE / 111_195
    coords = [(30 + lat_span * i / n, -97.0) for i in range(n + 1)]
    speed = mph * METERS_PER_MILE / H
    return Route(coords, [haversine_m(coords[i], coords[i + 1]) / speed for i in range(n)])


class TestCheckpointDistances:
    @pytest.mark.parametrize("interval, count", [(10, 11), (25, 5), (50, 3)])
    def test_every_interval_plus_destination(self, interval, count):
        total = 100 * METERS_PER_MILE
        ds = checkpoint_distances(total, interval)
        assert len(ds) == count
        assert ds[0] == 0 and ds[-1] == total
        assert ds[1] == pytest.approx(interval * METERS_PER_MILE)

    def test_short_final_gap_still_ends_at_destination(self):
        ds = checkpoint_distances(60 * METERS_PER_MILE, 25)
        assert [round(d / METERS_PER_MILE) for d in ds] == [0, 25, 50, 60]

    def test_rejects_bad_interval(self):
        with pytest.raises(ValueError):
            checkpoint_distances(1000, 0)


class TestCheckpoints:
    def test_segments_tile_the_route_exactly_once(self):
        tl = Timeline.build(straight_route(130, 60), DEP, max_speed_mph=65, hos=False)
        cps = build_checkpoints(tl, 25)
        assert cps[0].segment_start_m == 0
        assert cps[-1].segment_end_m == pytest.approx(tl.distance_m)
        for a, b in zip(cps, cps[1:]):
            assert a.segment_end_m == pytest.approx(b.segment_start_m)
        assert sum(c.segment_miles for c in cps) == pytest.approx(130, rel=1e-3)

    def test_eta_uses_truck_arrival_time(self):
        tl = Timeline.build(straight_route(120, 60), DEP, max_speed_mph=65, hos=False)
        cps = build_checkpoints(tl, 10)
        assert abs((cps[6].eta - (DEP + timedelta(hours=1))).total_seconds()) < 30  # mile 60 at 60 mph
        assert abs((cps[-1].eta - (DEP + timedelta(hours=2))).total_seconds()) < 30


class TestTruckSpeed:
    def test_fast_car_segments_are_capped_to_truck_speed(self):
        tl = Timeline.build(straight_route(130, 80), DEP, max_speed_mph=65, hos=False)
        assert tl.drive_s == pytest.approx(2 * H, rel=1e-3)  # 130 mi at 65 mph, not 80

    def test_slow_segments_keep_their_time(self):
        tl = Timeline.build(straight_route(90, 45), DEP, max_speed_mph=65, hos=False)
        assert tl.drive_s == pytest.approx(2 * H, rel=1e-3)


class TestHoursOfService:
    @pytest.mark.parametrize(
        "drive_h, elapsed_h",
        [
            (0, 0),
            (5, 5),
            (8, 8),  # no break needed yet
            (9, 9.5),  # 30-min break after 8 h
            (11, 11.5),  # arrival right at the 11 h limit: no reset
            (12, 11.5 + 10 + 1),  # 10 h reset, then 1 h more
            (22, 21.5 + 11.5),  # second full shift
            (30, 2 * 21.5 + 8),  # third shift, before its break
        ],
    )
    def test_elapsed_time(self, drive_h, elapsed_h):
        assert timing.elapsed_for_drive_time(drive_h * H) / H == pytest.approx(elapsed_h)

    def test_disabled(self):
        assert timing.elapsed_for_drive_time(30 * H, hos=False) == 30 * H

    def test_rest_stops_listed_in_order(self):
        stops = timing.rest_stops(20 * H)
        assert [(s.kind, s.drive_s / H, s.start_elapsed_s / H) for s in stops] == [
            ("break", 8, 8),
            ("rest", 11, 11.5),
            ("break", 19, 21.5 + 8),
        ]

    def test_no_stop_at_destination(self):
        assert timing.rest_stops(8 * H) == []
        assert [s.kind for s in timing.rest_stops(11 * H)] == ["break"]

    def test_checkpoint_after_a_rest_is_pushed_later(self):
        route = straight_route(780, 65, n=400)  # 12 h of driving
        no_hos = Timeline.build(route, DEP, 65, hos=False)
        hos = Timeline.build(route, DEP, 65, hos=True)
        assert hos.elapsed_s - no_hos.elapsed_s == pytest.approx(10.5 * H, rel=1e-3)

    def test_track_holds_position_during_rest(self):
        tl = Timeline.build(straight_route(780, 65, n=400), DEP, 65, hos=True)
        track = tl.position_track(5 * METERS_PER_MILE)
        times = [t for t, _ in track]
        assert times == sorted(times)
        rest = next(s for s in tl.rest_stops() if s.kind == "rest")
        during = [p for t, p in track if rest.start_elapsed_s <= t <= rest.start_elapsed_s + rest.duration_s]
        assert len({(round(p[0], 6), round(p[1], 6)) for p in during}) == 1


def test_route_validates_its_shape():
    with pytest.raises(ValueError):
        Route([(0, 0), (1, 1)], [1.0, 2.0])

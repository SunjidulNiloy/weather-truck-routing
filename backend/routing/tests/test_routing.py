import pytest

from routing.domain.route import Route
from routing.services import routing as osrm
from routing.services.http import UpstreamError


def osrm_route(coords_lonlat, leg_durations, summaries=("I 80",)):
    return {
        "geometry": {"type": "LineString", "coordinates": coords_lonlat},
        "legs": [{"annotation": {"duration": d}, "summary": s} for d, s in zip(leg_durations, summaries)],
        "distance": 0,
        "duration": sum(sum(d) for d in leg_durations),
    }


def line(lat0, lon0, lat1, lon1, n=50):
    return [(lat0 + (lat1 - lat0) * i / n, lon0 + (lon1 - lon0) * i / n) for i in range(n + 1)]


class TestParse:
    def test_single_leg(self):
        r = osrm.parse_osrm_route(osrm_route([[-87.6, 41.8], [-88.0, 41.5], [-90.2, 38.6]], [[60, 600]]))
        assert r.coords[0] == (41.8, -87.6)  # converted to (lat, lon)
        assert r.segment_durations_s == [60, 600]
        assert r.summary == "I 80"

    def test_multi_leg_via_point(self):
        r = osrm.parse_osrm_route(
            osrm_route([[0, 0], [0, 1], [0, 2], [0, 3]], [[10, 20], [30]], summaries=("I 55", "I 44"))
        )
        assert r.segment_durations_s == [10, 20, 30]
        assert r.summary == "I 55, I 44"

    def test_mismatch_is_an_error(self):
        with pytest.raises(UpstreamError):
            osrm.parse_osrm_route(osrm_route([[0, 0], [0, 1]], [[1, 2]]))


class TestOverlap:
    def test_same_route_fully_overlaps(self):
        a = Route(line(40, -100, 40, -95), [60.0] * 50)
        assert osrm.overlap_fraction(a, a) == 1.0

    def test_distinct_route(self):
        a = Route(line(40, -100, 40, -95), [60.0] * 50)
        b = Route(line(41, -100, 41, -95), [60.0] * 50)
        assert osrm.overlap_fraction(b, a) == 0.0


def test_via_points_are_on_both_sides():
    base = Route(line(40, -100, 40, -90), [60.0] * 50)
    north, south = osrm.via_points(base, 0.2)
    assert north[0] > 40.5 and south[0] < 39.5
    assert north[1] == pytest.approx(-95, abs=0.01)


class TestAlternatives:
    def test_fills_up_to_three_with_via_routes(self, monkeypatch):
        main = osrm_route([[lon, lat] for lat, lon in line(40, -100, 40, -90)], [[100.0] * 50])
        north = osrm_route(
            [[lon, lat] for lat, lon in line(40, -100, 41.5, -95) + line(41.5, -95, 40, -90)[1:]], [[55.0] * 100]
        )
        south = osrm_route(
            [[lon, lat] for lat, lon in line(40, -100, 38.5, -95) + line(38.5, -95, 40, -90)[1:]], [[57.5] * 100]
        )
        calls = []

        def fake_get_json(service, url, params=None):
            calls.append(url)
            n_points = url.rsplit("/", 1)[1].count(";") + 1
            if n_points == 2:
                return {"code": "Ok", "routes": [main]}
            via_lat = float(url.rsplit("/", 1)[1].split(";")[1].split(",")[1])
            return {"code": "Ok", "routes": [north if via_lat > 40 else south]}

        monkeypatch.setattr(osrm, "get_json", fake_get_json)
        routes = osrm.OsrmRouting().routes((40, -100), (40, -90))
        assert len(routes) == 3
        assert len(calls) == 3

    def test_rejects_slow_or_duplicate_detours(self, monkeypatch):
        main = osrm_route([[lon, lat] for lat, lon in line(40, -100, 40, -90)], [[100.0] * 50])
        slow = osrm_route(
            [[lon, lat] for lat, lon in line(40, -100, 45, -95) + line(45, -95, 40, -90)[1:]], [[1000.0] * 100]
        )

        def fake_get_json(service, url, params=None):
            n_points = url.rsplit("/", 1)[1].count(";") + 1
            return {"code": "Ok", "routes": [main if n_points == 2 else slow]}

        monkeypatch.setattr(osrm, "get_json", fake_get_json)
        assert len(osrm.OsrmRouting().routes((40, -100), (40, -90))) == 1

    def test_no_route(self, monkeypatch):
        monkeypatch.setattr(osrm, "get_json", lambda *a, **k: {"code": "NoRoute", "message": "Impossible route"})
        with pytest.raises(osrm.NoRouteError):
            osrm.OsrmRouting().routes((40, -100), (21, -157))


def test_decode_polyline_matches_the_reference_example():
    from routing.services.routing import decode_polyline

    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    assert pts == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_road_summary_joins_legs_without_repeats():
    from routing.services.routing import road_summary

    legs = [{"summary": "I 55, I 70"}, {"summary": "I 70, I 25"}, {"summary": ""}]
    assert road_summary(legs) == "I 55, I 70, I 25"
    assert road_summary([{"summary": "A, B, C, D"}]) == "A, B, C"
    # OSRM sometimes separates names with a semicolon and repeats a road across legs.
    assert road_summary([{"summary": "I 30; US 67"}, {"summary": "I 30, US 63"}]) == "I 30, US 67, US 63"

from datetime import UTC, datetime, timedelta

import pytest

from routing.domain.recommendation import Candidate, Segment, recommend, summarize
from routing.domain.risk import RiskLevel


def departure(hours=1):
    return (datetime.now(UTC) + timedelta(hours=hours)).isoformat()


def plan(client, **over):
    body = {
        "origin": {"label": "Chicago, IL"},
        "destination": {"label": "Denver, CO"},
        "departure_time": departure(),
        "load_weight_lb": 35000,
        "checkpoint_interval_miles": 25,
    }
    body.update(over)
    return client.post("/api/plan", body, content_type="application/json")


@pytest.mark.usefixtures("demo_mode")
class TestPlan:
    def test_three_routes_with_checkpoints_and_one_recommendation(self, client):
        resp = plan(client)
        assert resp.status_code == 200, resp.content
        data = resp.json()
        assert len(data["routes"]) == 3
        assert sum(r["recommended"] for r in data["routes"]) == 1
        assert sorted(r["rank"] for r in data["routes"]) == [1, 2, 3]
        for r in data["routes"]:
            cps = r["checkpoints"]
            assert cps[0]["mile"] == 0 and cps[-1]["mile"] == r["distance_miles"]
            assert all(b["eta"] >= a["eta"] for a, b in zip(cps, cps[1:]))
            covered = sum(c["segment_miles"] for c in cps)
            assert covered == pytest.approx(r["distance_miles"], abs=0.5)
            miles = sum(r["risk_summary"]["miles_by_level"].values()) + r["risk_summary"]["unknown_miles"]
            assert miles == pytest.approx(r["distance_miles"], abs=0.5)

    def test_recommendation_matches_the_ranking_rules(self, client):
        data = plan(client).json()
        cands = []
        for r in data["routes"]:
            segs = [
                Segment(c["segment_miles"], None if c["risk"]["level"] is None else RiskLevel(c["risk"]["level"]))
                for c in r["checkpoints"]
            ]
            cands.append(Candidate(r["id"], r["name"], summarize(segs), r["duration_s"]))
        assert recommend(cands).best == data["recommendation"]["route_id"]

    @pytest.mark.parametrize("interval, expected", [(10, 10), (25, 25), (50, 50)])
    def test_checkpoint_interval(self, client, interval, expected):
        r = plan(client, checkpoint_interval_miles=interval).json()["routes"][0]
        assert r["checkpoints"][1]["mile"] == expected

    def test_heavier_load_never_lowers_risk(self, client):
        dep = departure(2)
        light = plan(client, load_weight_lb=10_000, departure_time=dep).json()
        heavy = plan(client, load_weight_lb=45_000, departure_time=dep).json()
        for lr, hr in zip(light["routes"], heavy["routes"]):
            for lc, hc in zip(lr["checkpoints"], hr["checkpoints"]):
                assert hc["risk"]["level"] >= lc["risk"]["level"]

    def test_hos_breaks_add_rest_stops(self, client):
        on = plan(client, hos_breaks=True).json()["routes"][0]
        off = plan(client, hos_breaks=False).json()["routes"][0]
        assert on["rest_stops"] and not off["rest_stops"]
        assert on["duration_s"] > off["duration_s"] == on["drive_duration_s"]

    def test_coordinates_skip_geocoding(self, client):
        resp = plan(client, origin={"lat": 41.0, "lon": -90.0, "label": "Somewhere"})
        assert resp.json()["origin"] == {"label": "Somewhere", "lat": 41.0, "lon": -90.0}


@pytest.mark.usefixtures("demo_mode")
class TestValidation:
    def test_bad_interval(self, client):
        resp = plan(client, checkpoint_interval_miles=15)
        assert resp.status_code == 400
        assert "checkpoint_interval_miles" in resp.json()["fields"]

    def test_departure_too_far_ahead(self, client):
        assert plan(client, departure_time=departure(24 * 30)).status_code == 400

    def test_negative_load(self, client):
        assert plan(client, load_weight_lb=-1).status_code == 400

    def test_unknown_place(self, client):
        resp = plan(client, destination={"label": "Atlantis"})
        assert resp.status_code == 400
        assert resp.json()["field"] == "destination"

    def test_same_place(self, client):
        resp = plan(client, destination={"label": "Chicago, IL"})
        assert resp.status_code == 400


@pytest.mark.usefixtures("demo_mode")
class TestHeatmap:
    def test_49_frames_for_corridor_cells(self, client, settings):
        routes = [r["geometry"] for r in plan(client).json()["routes"]]
        resp = client.post(
            "/api/heatmap",
            {"routes": routes, "departure_time": departure(), "load_weight_lb": 35000},
            content_type="application/json",
        )
        assert resp.status_code == 200
        data = resp.json()
        n = len(data["cells"])
        assert 0 < n <= settings.HEATMAP_MAX_CELLS
        assert len(data["times"]) == 49
        for layer in data["layers"].values():
            assert len(layer) == 49 and all(len(frame) == n for frame in layer)
        g = data["grid"]
        assert all(0 <= i < g["cols"] * g["rows"] for i in data["cells"])
        assert g["north"] > g["south"] and g["east"] > g["west"]

    def test_rejects_bad_coordinates(self, client):
        resp = client.post(
            "/api/heatmap",
            {"routes": [[[95, 0], [0, 0]]], "departure_time": departure(), "load_weight_lb": 1},
            content_type="application/json",
        )
        assert resp.status_code == 400


@pytest.mark.usefixtures("demo_mode")
def test_geocode(client):
    assert client.get("/api/geocode?q=den").json()["results"][0]["label"] == "Denver, CO"
    assert client.get("/api/geocode?q=39.7, -105").json()["results"][0]["lat"] == 39.7


def test_upstream_failure_is_reported(client, monkeypatch, settings):
    from routing.services import providers
    from routing.services.http import UpstreamError

    settings.DEMO_MODE = False
    providers.reset()

    class Down:
        def routes(self, *a):
            raise UpstreamError("OSRM", "could not reach the service")

    monkeypatch.setattr("routing.planner.routing_provider", lambda: Down())
    resp = plan(client, origin={"lat": 41.0, "lon": -90.0}, destination={"lat": 39.0, "lon": -100.0})
    assert resp.status_code == 502
    assert "OSRM" in resp.json()["error"]
    providers.reset()


def test_real_provider_path_with_recorded_shapes(client, monkeypatch, settings):
    """Runs the OSRM + Open-Meteo code path end to end, with HTTP replaced by
    responses shaped like the real APIs (multi-location list, unixtime, units)."""
    from datetime import date as date_cls

    from routing.services import providers
    from routing.services import routing as osrm_mod
    from routing.services import weather as om_mod

    settings.DEMO_MODE = False
    providers.reset()

    def osrm_line(lat_off):
        pts = [[-87.6 - i * 0.17, 41.8 + lat_off * (1 - abs(50 - i) / 50)] for i in range(101)]
        return {
            "geometry": {"coordinates": pts},
            "legs": [{"annotation": {"duration": [100.0] * 100}, "summary": "I 80"}],
        }

    def fake_osrm(service, url, params=None):
        assert params["alternatives"] == "3" and params["annotations"] == "duration"
        return {"code": "Ok", "routes": [osrm_line(0), osrm_line(1.0), osrm_line(-1.0)]}

    om_calls = []

    def fake_open_meteo(service, url, params=None):
        om_calls.append(params)
        lats = [float(x) for x in params["latitude"].split(",")]
        start = date_cls.fromisoformat(params["start_date"])
        end = date_cls.fromisoformat(params["end_date"])
        t0 = int(datetime(start.year, start.month, start.day, tzinfo=UTC).timestamp())
        hours = ((end - start).days + 1) * 24
        out = []
        for lat in lats:
            # Windier further north: 41.8N (route A) is Moderate, the northern
            # detour B reaches No Travel, the southern detour C is calm.
            wind = max(0.0, (lat - 40.9) * 30)
            out.append(
                {
                    "latitude": lat,
                    "hourly_units": {
                        "time": "unixtime",
                        "wind_speed_10m": "mp/h",
                        "wind_gusts_10m": "mp/h",
                        "rain": "inch",
                        "showers": "inch",
                        "snowfall": "inch",
                        "temperature_2m": "°F",
                    },
                    "hourly": {
                        "time": [t0 + 3600 * h for h in range(hours)],
                        "wind_speed_10m": [wind] * hours,
                        "wind_gusts_10m": [wind * 1.3] * hours,
                        "rain": [0.0] * hours,
                        "showers": [0.0] * hours,
                        "snowfall": [0.0] * hours,
                        "temperature_2m": [30.0] * hours,
                    },
                }
            )
        return out if len(out) > 1 else out[0]

    monkeypatch.setattr(osrm_mod, "get_json", fake_osrm)
    monkeypatch.setattr(om_mod, "get_json", fake_open_meteo)
    resp = plan(client, origin={"lat": 41.8, "lon": -87.6}, destination={"lat": 41.8, "lon": -104.6})
    providers.reset()

    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert om_calls and all(p["wind_speed_unit"] == "mph" and p["timeformat"] == "unixtime" for p in om_calls)
    by_id = {r["id"]: r for r in data["routes"]}
    # B crosses No Travel wind; C is longer than A but calmer, so it wins on average risk.
    assert by_id["B"]["risk_summary"]["miles_by_level"]["no_travel"] > 0
    assert data["recommendation"]["route_id"] == "C"
    assert by_id["A"]["risk_summary"]["max_label"] == "Moderate"
    assert by_id["C"]["duration_s"] > by_id["A"]["duration_s"]
    assert any("load" in (f["note"] or "") for c in by_id["B"]["checkpoints"] for f in c["risk"]["factors"])

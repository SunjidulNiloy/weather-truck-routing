from datetime import UTC, datetime, timedelta

import pytest

from routing.services.timezones import tz_at


def test_time_zone_lookup_for_us_cities():
    assert tz_at(41.88, -87.63) == "America/Chicago"
    assert tz_at(39.74, -104.99) == "America/Denver"
    assert tz_at(33.45, -112.07) == "America/Phoenix"


@pytest.mark.usefixtures("demo_mode")
def test_local_departure_is_placed_in_the_origin_time_zone(client):
    # 08:00 in Chicago, tomorrow; the demo providers stand in for the real APIs.
    day = (datetime.now(UTC) + timedelta(days=1)).date()
    body = {
        "origin": {"lat": 41.88, "lon": -87.63, "label": "Chicago"},
        "destination": {"lat": 39.74, "lon": -104.99, "label": "Denver"},
        "departure_local": f"{day.isoformat()}T08:00",
        "load_weight_lb": 20000,
    }
    resp = client.post("/api/plan", body, content_type="application/json")
    assert resp.status_code == 200, resp.content[:300]
    data = resp.json()
    assert data["origin"]["tz"] == "America/Chicago"
    assert data["destination"]["tz"] == "America/Denver"
    dep = datetime.fromisoformat(data["departure"].replace("Z", "+00:00"))
    # Chicago is UTC-6 in winter and UTC-5 in summer.
    assert dep.astimezone(UTC).hour in (13, 14) and dep.astimezone(UTC).minute == 0


@pytest.mark.usefixtures("demo_mode")
def test_departure_is_required(client):
    body = {"origin": {"lat": 41.88, "lon": -87.63}, "destination": {"lat": 39.74, "lon": -104.99}, "load_weight_lb": 1}
    resp = client.post("/api/plan", body, content_type="application/json")
    assert resp.status_code == 400
    assert "departure_time" in resp.json()["fields"]

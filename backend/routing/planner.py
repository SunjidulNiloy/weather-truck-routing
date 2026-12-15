"""Trip planning: routes -> truck timelines -> checkpoints -> weather -> risk -> ranking."""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from django.conf import settings

from .domain.geo import METERS_PER_MILE, LatLon, interpolate_along, simplify
from .domain.recommendation import Candidate, Segment, recommend, summarize
from .domain.risk import RiskAssessment, RiskLevel, WeatherSample, assess
from .domain.route import Checkpoint, Timeline, build_checkpoints
from .services.geocoding import Place
from .services.providers import routing_provider, weather_provider
from .services.timezones import tz_at

ROUTE_IDS = "ABC"
DRAW_TOLERANCE_DEG = 0.0008  # ~80 m: plenty for drawing, far fewer points
TRACK_STEP_MILES = 5
FORECAST_PAST_DAYS = 90  # Open-Meteo serves this far back
FORECAST_AHEAD_DAYS = 15  # ...and this far ahead


@dataclass(frozen=True)
class TripRequest:
    origin: Place
    destination: Place
    departure: datetime  # timezone-aware
    load_lb: float
    interval_miles: float
    hos: bool = True


def weather_window(departure: datetime, last_arrival: datetime, today: date | None = None) -> tuple[date, date]:
    """Dates to request forecasts for, clamped to what the forecast API serves.

    The window always spans at least a week so that requests for nearby
    departure times reuse the same cached forecasts.
    """
    today = today or datetime.now(UTC).date()
    start = (departure - timedelta(hours=1)).astimezone(UTC).date()
    end = max(
        last_arrival.astimezone(UTC).date(),
        (departure + timedelta(hours=49)).astimezone(UTC).date(),
        start + timedelta(days=7),
    )
    start = max(start, today - timedelta(days=FORECAST_PAST_DAYS))
    end = min(end, today + timedelta(days=FORECAST_AHEAD_DAYS))
    return start, max(start, end)


def _segment_path(tl: Timeline, start_m: float, end_m: float) -> list[LatLon]:
    lo = bisect.bisect_right(tl.cum_m, start_m)
    hi = bisect.bisect_left(tl.cum_m, end_m)
    pts = [interpolate_along(tl.coords, tl.cum_m, start_m)]
    pts += tl.coords[lo:hi]
    pts.append(interpolate_along(tl.coords, tl.cum_m, end_m))
    return simplify(pts, DRAW_TOLERANCE_DEG)


def _round_pt(p: LatLon) -> list[float]:
    return [round(p[0], 5), round(p[1], 5)]


def _iso(dt: datetime) -> str:
    return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _weather_dict(s: WeatherSample | None) -> dict | None:
    if s is None:
        return None
    return {
        "wind_mph": s.wind_mph,
        "gust_mph": s.gust_mph,
        "rain_in_hr": s.rain_in_hr,
        "snow_in_hr": s.snow_in_hr,
        "temperature_f": s.temperature_f,
    }


def _risk_dict(a: RiskAssessment | None) -> dict:
    if a is None:
        return {"level": None, "label": "No forecast", "factors": [], "drivers": []}
    return {
        "level": int(a.level),
        "label": a.level.label,
        "factors": [
            {"name": f.name, "value": f.value, "level": int(f.level), "label": f.level.label, "note": f.note}
            for f in a.factors
        ],
        "drivers": [f.name for f in a.drivers],
    }


def _summary_dict(s) -> dict:
    return {
        "miles_by_level": {lvl.key: round(s.miles(lvl), 1) for lvl in RiskLevel},
        "unknown_miles": round(s.unknown_miles, 1),
        "average_risk": round(s.average_risk, 3),
        "max_level": None if s.max_level is None else int(s.max_level),
        "max_label": "No forecast" if s.max_level is None else s.max_level.label,
    }


def plan_trip(req: TripRequest) -> dict:
    routes = routing_provider().routes((req.origin.lat, req.origin.lon), (req.destination.lat, req.destination.lon))
    timelines = [Timeline.build(r, req.departure, settings.TRUCK_MAX_SPEED_MPH, req.hos) for r in routes]
    checkpoints: list[list[Checkpoint]] = [build_checkpoints(tl, req.interval_miles) for tl in timelines]

    last_arrival = max(tl.departure + timedelta(seconds=tl.elapsed_s) for tl in timelines)
    start, end = weather_window(req.departure, last_arrival)
    flat = [cp for cps in checkpoints for cp in cps]
    series = weather_provider().series_for([cp.point for cp in flat], start, end)
    samples = iter(s.sample(cp.eta.timestamp()) for s, cp in zip(series, flat))

    out_routes = []
    candidates = []
    for idx, (route, tl, cps) in enumerate(zip(routes, timelines, checkpoints)):
        rid = ROUTE_IDS[idx]
        name = f"Route {rid}"
        cp_out = []
        segments = []
        for cp in cps:
            sample = next(samples)
            risk = assess(sample, req.load_lb) if sample else None
            segments.append(Segment(cp.segment_miles, risk.level if risk else None))
            cp_out.append(
                {
                    "index": cp.index,
                    "mile": round(cp.mile, 1),
                    "lat": round(cp.point[0], 5),
                    "lon": round(cp.point[1], 5),
                    "eta": _iso(cp.eta),
                    "elapsed_s": round(cp.elapsed_s),
                    "segment_start_mile": round(cp.segment_start_m / METERS_PER_MILE, 2),
                    "segment_end_mile": round(cp.segment_end_m / METERS_PER_MILE, 2),
                    "segment_miles": round(cp.segment_miles, 2),
                    "path": [_round_pt(p) for p in _segment_path(tl, cp.segment_start_m, cp.segment_end_m)],
                    "weather": _weather_dict(sample),
                    "risk": _risk_dict(risk),
                }
            )
        summary = summarize(segments)
        candidates.append(Candidate(rid, name, summary, tl.elapsed_s))
        out_routes.append(
            {
                "id": rid,
                "name": name,
                "via": route.summary,
                "distance_miles": round(tl.distance_m / METERS_PER_MILE, 1),
                "drive_duration_s": round(tl.drive_s),
                "duration_s": round(tl.elapsed_s),
                "departure": _iso(req.departure),
                "arrival": _iso(tl.departure + timedelta(seconds=tl.elapsed_s)),
                "geometry": [_round_pt(p) for p in simplify(tl.coords, DRAW_TOLERANCE_DEG)],
                "checkpoints": cp_out,
                "rest_stops": [
                    {
                        "kind": stop.kind,
                        "lat": round(p[0], 5),
                        "lon": round(p[1], 5),
                        "mile": round(d / METERS_PER_MILE, 1),
                        "start": _iso(req.departure + timedelta(seconds=stop.start_elapsed_s)),
                        "duration_s": round(stop.duration_s),
                    }
                    for stop in tl.rest_stops()
                    for d in [tl.distance_at_drive_s(stop.drive_s)]
                    for p in [tl.point_at(d)]
                ],
                "track": [
                    [round(t), round(p[0], 5), round(p[1], 5)]
                    for t, p in tl.position_track(TRACK_STEP_MILES * METERS_PER_MILE)
                ],
                "risk_summary": _summary_dict(summary),
            }
        )

    rec = recommend(candidates)
    rank = {rid: i + 1 for i, rid in enumerate(rec.ranking)}
    for r in out_routes:
        r["rank"] = rank[r["id"]]
        r["recommended"] = r["id"] == rec.best
    return {
        "origin": {**req.origin.as_dict(), "tz": tz_at(req.origin.lat, req.origin.lon)},
        "destination": {**req.destination.as_dict(), "tz": tz_at(req.destination.lat, req.destination.lon)},
        "departure": _iso(req.departure),
        "load_weight_lb": req.load_lb,
        "checkpoint_interval_miles": req.interval_miles,
        "hos_breaks": req.hos,
        "demo_mode": settings.DEMO_MODE,
        "forecast_window": {"start": start.isoformat(), "end": end.isoformat()},
        "routes": out_routes,
        "recommendation": {
            "route_id": rec.best,
            "ranking": rec.ranking,
            "reasons": rec.reasons,
            "warnings": rec.warnings,
        },
    }

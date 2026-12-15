import logging
from zoneinfo import ZoneInfo

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from .heatmap import build_heatmap
from .planner import TripRequest, plan_trip
from .serializers import INTERVALS, MAX_DAYS_AHEAD, HeatmapSerializer, PlanSerializer, departure_problem
from .services.geocoding import Place
from .services.http import UpstreamError
from .services.providers import geocoder, weather_provider
from .services.routing import NoRouteError
from .services.timezones import tz_at
from .services.weather import WeatherNeeded

log = logging.getLogger(__name__)


def _error(message: str, code: int, field: str | None = None) -> Response:
    body = {"error": message}
    if field:
        body["field"] = field
    return Response(body, status=code)


@api_view(["GET"])
def health(_request: Request) -> Response:
    return Response({"ok": True})


@api_view(["GET"])
def config(_request: Request) -> Response:
    return Response(
        {
            "demo_mode": settings.DEMO_MODE,
            "checkpoint_intervals": list(INTERVALS),
            "max_days_ahead": MAX_DAYS_AHEAD,
            "corridor_miles": settings.HEATMAP_CORRIDOR_MILES,
            "truck_max_speed_mph": settings.TRUCK_MAX_SPEED_MPH,
        }
    )


@api_view(["GET"])
def geocode(request: Request) -> Response:
    q = request.query_params.get("q", "").strip()
    if len(q) < 2:
        return Response({"results": []})
    try:
        places = geocoder().search(q[:200])
    except UpstreamError as exc:
        return _error(f"Place search is unavailable right now ({exc.message}).", status.HTTP_502_BAD_GATEWAY)
    return Response({"results": [{**p.as_dict(), "tz": tz_at(p.lat, p.lon)} for p in places]})


def _weather_needed(exc: WeatherNeeded) -> Response:
    """Ask the browser to fetch these forecasts itself and send the request again."""
    log.info("Open-Meteo refused the server (%s); asking the browser for %d cells", exc.reason, len(exc.cells))
    return Response(
        {"error": f"The weather service is limiting this server ({exc.reason}).", "weather_needed": exc.as_dict()},
        status=status.HTTP_409_CONFLICT,
    )


def _supply_weather(d: dict) -> Response | None:
    """Store forecasts sent by the browser; return an error response if they are unusable."""
    supplied = d.get("weather")
    if not supplied:
        return None
    provider = weather_provider()
    if not hasattr(provider, "supply"):
        return None
    try:
        provider.supply(supplied["cells"], supplied["data"], supplied["start_date"], supplied["end_date"])
    except ValueError as exc:
        return _error(f"The forecasts sent with the request could not be used ({exc}).", 400)
    return None


def _resolve(data: dict, field: str) -> Place:
    if "lat" in data and "lon" in data:
        label = data.get("label") or f"{data['lat']:.5f}, {data['lon']:.5f}"
        return Place(label, data["lat"], data["lon"])
    results = geocoder().search(data["label"], limit=1)
    if not results:
        raise LookupError(field)
    return results[0]


@api_view(["POST"])
def plan(request: Request) -> Response:
    ser = PlanSerializer(data=request.data)
    if not ser.is_valid():
        return Response({"error": "Please check the trip details.", "fields": ser.errors}, status=400)
    d = ser.validated_data
    try:
        origin = _resolve(d["origin"], "origin")
        destination = _resolve(d["destination"], "destination")
    except LookupError as exc:
        which = str(exc.args[0])
        return _error(f"Couldn't find the {which}. Try a city and state, or pick a suggestion.", 400, which)
    except UpstreamError as exc:
        return _error(f"Place search is unavailable right now ({exc.message}).", 502)
    if (round(origin.lat, 4), round(origin.lon, 4)) == (round(destination.lat, 4), round(destination.lon, 4)):
        return _error("Origin and destination are the same place.", 400)

    if "departure_time" in d:
        departure = d["departure_time"]
    else:
        # A wall-clock time at the origin: place it in the origin's time zone.
        departure = d["departure_local"].replace(tzinfo=ZoneInfo(tz_at(origin.lat, origin.lon)))
        if problem := departure_problem(departure):
            return Response(
                {"error": "Please check the trip details.", "fields": {"departure_time": [problem]}}, status=400
            )

    if bad := _supply_weather(d):
        return bad
    req = TripRequest(
        origin=origin,
        destination=destination,
        departure=departure,
        load_lb=d["load_weight_lb"],
        interval_miles=float(d["checkpoint_interval_miles"]),
        hos=d["hos_breaks"],
    )
    try:
        return Response(plan_trip(req))
    except NoRouteError as exc:
        return _error(str(exc), 422)
    except WeatherNeeded as exc:
        return _weather_needed(exc)
    except UpstreamError as exc:
        log.warning("Upstream failure while planning: %s", exc)
        return _error(f"{exc.service} is unavailable right now ({exc.message}). Please try again.", 502)


@api_view(["POST"])
def heatmap(request: Request) -> Response:
    ser = HeatmapSerializer(data=request.data)
    if not ser.is_valid():
        return Response({"error": "Invalid heatmap request.", "fields": ser.errors}, status=400)
    d = ser.validated_data
    lines = [[(p[0], p[1]) for p in line] for line in d["routes"]]
    if bad := _supply_weather(d):
        return bad
    try:
        return Response(build_heatmap(lines, d["departure_time"], d["load_weight_lb"], d["hours"]))
    except WeatherNeeded as exc:
        return _weather_needed(exc)
    except UpstreamError as exc:
        log.warning("Upstream failure while building heatmap: %s", exc)
        return _error(f"{exc.service} is unavailable right now ({exc.message}).", 502)

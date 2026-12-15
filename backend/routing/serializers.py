from datetime import UTC, datetime, timedelta

from rest_framework import serializers

MAX_LOAD_LB = 120_000
INTERVALS = (10, 25, 50)
MAX_DAYS_AHEAD = 10  # forecast skill falls off quickly; Open-Meteo stops at 16 days
MAX_HOURS_BACK = 6


class PlaceSerializer(serializers.Serializer):
    """Either a picked suggestion (lat/lon) or free text to geocode."""

    label = serializers.CharField(max_length=300, required=False, allow_blank=True)
    lat = serializers.FloatField(min_value=-90, max_value=90, required=False)
    lon = serializers.FloatField(min_value=-180, max_value=180, required=False)

    def validate(self, attrs):
        has_coords = "lat" in attrs and "lon" in attrs
        if not has_coords and not attrs.get("label", "").strip():
            raise serializers.ValidationError("Enter a place.")
        return attrs


class SuppliedWeatherSerializer(serializers.Serializer):
    """Forecasts the browser fetched from Open-Meteo after a ``weather_needed`` answer."""

    start_date = serializers.DateField()
    end_date = serializers.DateField()
    cells = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2), max_length=1200
    )
    data = serializers.ListField(child=serializers.DictField(), max_length=1200)


def departure_problem(value: datetime) -> str | None:
    """Why a (timezone-aware) departure can't be planned, or None if it can."""
    now = datetime.now(UTC)
    if value < now - timedelta(hours=MAX_HOURS_BACK):
        return "Departure can't be more than 6 hours in the past."
    if value > now + timedelta(days=MAX_DAYS_AHEAD):
        return f"Departure must be within {MAX_DAYS_AHEAD} days, the useful forecast range."
    return None


class PlanSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    # Either an exact instant, or a wall-clock time at the origin ("2026-12-15T17:00"),
    # which the API places in the origin's time zone once it knows where that is.
    departure_time = serializers.DateTimeField(required=False)
    departure_local = serializers.DateTimeField(required=False, input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S"])
    load_weight_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    checkpoint_interval_miles = serializers.ChoiceField(choices=INTERVALS, default=25)
    hos_breaks = serializers.BooleanField(default=True)
    weather = SuppliedWeatherSerializer(required=False)

    def validate_departure_time(self, value: datetime) -> datetime:
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        value = value.replace(microsecond=0)
        if problem := departure_problem(value):
            raise serializers.ValidationError(problem)
        return value

    def validate_departure_local(self, value: datetime) -> datetime:
        # DRF makes naive input aware in the server's zone; keep only the wall-clock time.
        return value.replace(tzinfo=None, second=0, microsecond=0)

    def validate(self, attrs):
        if "departure_time" not in attrs and "departure_local" not in attrs:
            raise serializers.ValidationError({"departure_time": "Pick a departure date and time."})
        return attrs


class LatLonListField(serializers.ListField):
    child = serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2)


class HeatmapSerializer(serializers.Serializer):
    routes = serializers.ListField(child=LatLonListField(min_length=2, max_length=5000), min_length=1, max_length=3)
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LB)
    hours = serializers.IntegerField(min_value=1, max_value=48, default=48)
    weather = SuppliedWeatherSerializer(required=False)

    def validate_routes(self, value):
        for line in value:
            for lat, lon in line:
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    raise serializers.ValidationError("Coordinates out of range.")
        return value

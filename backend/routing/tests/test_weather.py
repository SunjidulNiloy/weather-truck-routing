import pytest

from routing.domain.weather import WeatherSeries
from routing.services.http import UpstreamError
from routing.services.weather import parse_location, snap

T0 = 1_765_000_800  # an exact hour


def series(**over):
    base = dict(
        times=[T0, T0 + 3600, T0 + 7200],
        wind_mph=[10.0, 20.0, 40.0],
        gust_mph=[15.0, 25.0, 50.0],
        rain_in=[0.0, 0.3, 0.05],
        snow_in=[0.0, 0.0, 1.2],
        temperature_f=[30.0, 32.0, None],
    )
    base.update(over)
    return WeatherSeries(**base)


class TestSampling:
    def test_wind_is_interpolated(self):
        s = series().sample(T0 + 1800)
        assert s.wind_mph == 15.0
        assert s.gust_mph == 20.0

    def test_precipitation_uses_the_hour_the_moment_falls_in(self):
        # Values are amounts for the hour ending at their timestamp.
        assert series().sample(T0 + 600).rain_in_hr == 0.3
        assert series().sample(T0 + 4000).rain_in_hr == 0.05
        assert series().sample(T0 + 4000).snow_in_hr == 1.2

    def test_exact_hour(self):
        s = series().sample(T0 + 3600)
        assert s.wind_mph == 20 and s.rain_in_hr == 0.3

    def test_outside_forecast_is_none(self):
        assert series().sample(T0 - 1) is None
        assert series().sample(T0 + 7201) is None

    def test_missing_optional_values(self):
        assert series().sample(T0 + 5400).temperature_f == 32.0


class TestOpenMeteoParsing:
    def payload(self, units=None, **hourly):
        h = {
            "time": [T0, T0 + 3600],
            "wind_speed_10m": [10, 20],
            "wind_gusts_10m": [12, 30],
            "rain": [0.1, 0.2],
            "showers": [0.05, 0.0],
            "snowfall": [0.0, 0.4],
            "temperature_2m": [33.0, 31.0],
        }
        h.update(hourly)
        u = {
            "wind_speed_10m": "mp/h",
            "wind_gusts_10m": "mp/h",
            "rain": "inch",
            "showers": "inch",
            "snowfall": "inch",
            "temperature_2m": "°F",
        }
        u.update(units or {})
        return {"latitude": 40, "longitude": -100, "hourly": h, "hourly_units": u}

    def test_rain_includes_showers(self):
        s = parse_location(self.payload())
        assert s.rain_in == pytest.approx([0.15, 0.2])
        assert s.snow_in == [0.0, 0.4]

    def test_metric_units_are_converted(self):
        s = parse_location(
            self.payload(
                units={
                    "wind_speed_10m": "km/h",
                    "snowfall": "cm",
                    "rain": "mm",
                    "showers": "mm",
                    "temperature_2m": "°C",
                },
                wind_speed_10m=[100, 0],
                snowfall=[2.54, 0],
                rain=[25.4, 0],
                showers=[0, 0],
                temperature_2m=[0, 100],
            )
        )
        assert s.wind_mph[0] == pytest.approx(62.137, rel=1e-3)
        assert s.snow_in[0] == pytest.approx(1.0)
        assert s.rain_in[0] == pytest.approx(1.0)
        assert s.temperature_f == [32, 212]

    def test_null_values_become_zero_precip(self):
        s = parse_location(self.payload(rain=[None, 0.2], showers=[None, None], snowfall=[None, None]))
        assert s.rain_in == [0.0, 0.2]
        assert s.snow_in == [0.0, 0.0]

    def test_unknown_unit_is_an_error(self):
        with pytest.raises(UpstreamError):
            parse_location(self.payload(units={"wind_speed_10m": "furlongs/fortnight"}))

    def test_no_hourly_data_is_an_error(self):
        with pytest.raises(UpstreamError):
            parse_location({"hourly": {}})


def test_snap_groups_nearby_points():
    assert snap((40.012, -100.024)) == snap((39.989, -99.977)) == (40.0, -100.0)

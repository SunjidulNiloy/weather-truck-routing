import pytest

from routing.domain.risk import RiskLevel as L
from routing.domain.risk import (
    WeatherSample,
    apply_load_rules,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
)


@pytest.mark.parametrize(
    "mph, level",
    [
        (0, L.LOW),
        (24.9, L.LOW),
        (25, L.MODERATE),
        (34, L.MODERATE),
        (34.9, L.MODERATE),
        (35, L.HIGH),
        (44, L.HIGH),
        (44.9, L.HIGH),
        (45, L.SEVERE),
        (54, L.SEVERE),
        (54.9, L.SEVERE),
        (55, L.NO_TRAVEL),
        (80, L.NO_TRAVEL),
    ],
)
def test_wind_thresholds(mph, level):
    assert classify_wind(mph) == level


@pytest.mark.parametrize(
    "rate, level",
    [
        (0, L.LOW),
        (0.099, L.LOW),
        (0.10, L.MODERATE),
        (0.24, L.MODERATE),
        (0.25, L.HIGH),
        (0.49, L.HIGH),
        (0.50, L.SEVERE),
        (1.00, L.SEVERE),
        (1.001, L.NO_TRAVEL),
        (2.5, L.NO_TRAVEL),
    ],
)
def test_rain_thresholds(rate, level):
    assert classify_rain(rate) == level


@pytest.mark.parametrize(
    "rate, level",
    [
        (0, L.LOW),
        (0.49, L.LOW),
        (0.5, L.MODERATE),
        (0.99, L.MODERATE),
        (1.0, L.HIGH),
        (1.99, L.HIGH),
        (2.0, L.SEVERE),
        (3.0, L.SEVERE),
        (3.01, L.NO_TRAVEL),
    ],
)
def test_snow_thresholds(rate, level):
    assert classify_snow(rate) == level


class TestLoadRules:
    def test_55_mph_is_no_travel_for_any_load(self):
        for load in (0, 10_000, 80_000):
            assert apply_load_rules(55, load, classify_wind(55))[0] == L.NO_TRAVEL

    @pytest.mark.parametrize("load, level", [(30_000, L.SEVERE), (30_001, L.NO_TRAVEL), (45_000, L.NO_TRAVEL)])
    def test_45_to_54_mph_over_30k_lb_is_no_travel(self, load, level):
        for wind in (45, 50, 54.9):
            assert apply_load_rules(wind, load, classify_wind(wind))[0] == level

    @pytest.mark.parametrize("load, level", [(40_000, L.HIGH), (40_001, L.SEVERE), (35_000, L.HIGH)])
    def test_35_to_44_mph_over_40k_lb_is_severe(self, load, level):
        for wind in (35, 40, 44.9):
            assert apply_load_rules(wind, load, classify_wind(wind))[0] == level

    def test_light_wind_is_never_escalated(self):
        assert apply_load_rules(34.9, 80_000, L.MODERATE) == (L.MODERATE, None)

    def test_rule_explains_itself(self):
        level, note = apply_load_rules(47, 35_000, L.SEVERE)
        assert level == L.NO_TRAVEL
        assert "30,000" in note


class TestAssess:
    def test_overall_is_worst_factor(self):
        a = assess(WeatherSample(wind_mph=10, rain_in_hr=0.3, snow_in_hr=0.6), load_lb=20_000)
        assert a.level == L.HIGH
        assert [f.name for f in a.drivers] == ["rain"]

    def test_load_rule_raises_overall_level(self):
        light = assess(WeatherSample(wind_mph=40, rain_in_hr=0, snow_in_hr=0), load_lb=20_000)
        heavy = assess(WeatherSample(wind_mph=40, rain_in_hr=0, snow_in_hr=0), load_lb=42_000)
        assert light.level == L.HIGH
        assert heavy.level == L.SEVERE
        assert heavy.factors[0].note

    def test_calm_weather_has_no_drivers(self):
        a = assess(WeatherSample(wind_mph=5, rain_in_hr=0, snow_in_hr=0), load_lb=80_000)
        assert a.level == L.LOW
        assert a.drivers == []

"""Weather risk classification: the risk table and load rules from the brief.

Everything here is pure and unit-tested; no I/O.

Boundary interpretation (the table's ranges share their end points):
* Wind  : <25 Low, 25-34 Moderate, 35-44 High, 45-54 Severe, >=55 No Travel.
  Speeds are continuous, so each band is half-open, e.g. 34.6 mph is Moderate
  and 35.0 mph is High.
* Rain  : <0.10 Low, [0.10, 0.25) Moderate, [0.25, 0.50) High,
          [0.50, 1.00] Severe, >1.00 No Travel.
* Snow  : <0.5 Low, [0.5, 1.0) Moderate, [1.0, 2.0) High,
          [2.0, 3.0] Severe, >3.0 No Travel.
  A shared end point belongs to the higher band (the safer reading), except
  at the top where the table says "No Travel" starts strictly above 1.00 / 3.0.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def key(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


# Load rule thresholds.
NO_TRAVEL_WIND_MPH = 55.0
HEAVY_LOAD_NO_TRAVEL_LB = 30_000  # with 45-54 mph wind
HEAVY_LOAD_SEVERE_LB = 40_000  # with 35-44 mph wind


def classify_wind(mph: float) -> RiskLevel:
    if mph >= 55:
        return RiskLevel.NO_TRAVEL
    if mph >= 45:
        return RiskLevel.SEVERE
    if mph >= 35:
        return RiskLevel.HIGH
    if mph >= 25:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_rain(in_per_hr: float) -> RiskLevel:
    if in_per_hr > 1.00:
        return RiskLevel.NO_TRAVEL
    if in_per_hr >= 0.50:
        return RiskLevel.SEVERE
    if in_per_hr >= 0.25:
        return RiskLevel.HIGH
    if in_per_hr >= 0.10:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def classify_snow(in_per_hr: float) -> RiskLevel:
    if in_per_hr > 3.0:
        return RiskLevel.NO_TRAVEL
    if in_per_hr >= 2.0:
        return RiskLevel.SEVERE
    if in_per_hr >= 1.0:
        return RiskLevel.HIGH
    if in_per_hr >= 0.5:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def apply_load_rules(wind_mph: float, load_lb: float, wind_level: RiskLevel) -> tuple[RiskLevel, str | None]:
    """Escalate the wind level for heavy loads. Returns (level, rule note or None).

    * >=55 mph                      -> No Travel for any load
    * 45-54 mph and load >30,000 lb -> No Travel
    * 35-44 mph and load >40,000 lb -> Severe
    Rules only ever raise the level.
    """
    if wind_mph >= NO_TRAVEL_WIND_MPH:
        return RiskLevel.NO_TRAVEL, "Wind of 55 mph or more is No Travel for any load"
    if 45 <= wind_mph < 55 and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return RiskLevel.NO_TRAVEL, "Wind of 45-54 mph with a load over 30,000 lb is No Travel"
    if 35 <= wind_mph < 45 and load_lb > HEAVY_LOAD_SEVERE_LB:
        return max(wind_level, RiskLevel.SEVERE), "Wind of 35-44 mph with a load over 40,000 lb is Severe"
    return wind_level, None


@dataclass(frozen=True)
class WeatherSample:
    """Weather at one place and time, in the units of the risk table."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None
    temperature_f: float | None = None


@dataclass(frozen=True)
class Factor:
    name: str  # "wind" | "rain" | "snow"
    value: float
    level: RiskLevel
    note: str | None = None


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    factors: tuple[Factor, ...] = field(default_factory=tuple)

    @property
    def drivers(self) -> list[Factor]:
        """Factors that set the overall level (only those above Low)."""
        if self.level == RiskLevel.LOW:
            return []
        return [f for f in self.factors if f.level == self.level]


def assess(sample: WeatherSample, load_lb: float) -> RiskAssessment:
    """Overall risk at a checkpoint = worst of wind (after load rules), rain, snow."""
    base_wind = classify_wind(sample.wind_mph)
    wind_level, note = apply_load_rules(sample.wind_mph, load_lb, base_wind)
    factors = (
        Factor("wind", sample.wind_mph, wind_level, note),
        Factor("rain", sample.rain_in_hr, classify_rain(sample.rain_in_hr)),
        Factor("snow", sample.snow_in_hr, classify_snow(sample.snow_in_hr)),
    )
    return RiskAssessment(level=max(f.level for f in factors), factors=factors)

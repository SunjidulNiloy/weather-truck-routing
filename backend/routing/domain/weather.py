"""Hourly forecast series for one location, and sampling it at an exact time."""

from __future__ import annotations

import bisect
from dataclasses import dataclass

from .risk import WeatherSample

HOUR_S = 3600


@dataclass(frozen=True)
class WeatherSeries:
    """Hourly values at one location. `times` are unix seconds (UTC), ascending.

    Following Open-Meteo, `rain`/`snow` at time t are the amounts that fell in
    the hour ending at t, so they are already in inches per hour. Wind, gust
    and temperature are instantaneous values at t.
    """

    times: list[int]
    wind_mph: list[float]
    gust_mph: list[float | None]
    rain_in: list[float]
    snow_in: list[float]
    temperature_f: list[float | None]

    def covers(self, t: float) -> bool:
        # Precipitation for a time inside the first hour needs the next value.
        return bool(self.times) and self.times[0] <= t <= self.times[-1]

    def sample(self, t: float) -> WeatherSample | None:
        """Weather at unix time `t`, or None outside the forecast.

        * wind, gust, temperature: linear interpolation between the hours;
        * rain, snow: the rate of the hour the moment falls in (the value
          stamped at the end of that hour).
        """
        if not self.covers(t):
            return None
        times = self.times
        i = bisect.bisect_left(times, t)
        if i < len(times) and times[i] == t:
            lo = hi = i
            frac = 0.0
        else:
            lo, hi = i - 1, i
            frac = (t - times[lo]) / (times[hi] - times[lo])

        def lerp(values: list) -> float | None:
            a, b = values[lo], values[hi]
            if a is None or b is None:
                return a if b is None else b
            return a + (b - a) * frac

        wind = lerp(self.wind_mph)
        if wind is None:
            return None
        return WeatherSample(
            wind_mph=round(wind, 1),
            rain_in_hr=round(self.rain_in[hi] or 0.0, 3),
            snow_in_hr=round(self.snow_in[hi] or 0.0, 3),
            gust_mph=None if (g := lerp(self.gust_mph)) is None else round(g, 1),
            temperature_f=None if (tf := lerp(self.temperature_f)) is None else round(tf, 1),
        )

    def hour_index(self, t: float) -> int | None:
        """Index of the first hourly value at or after `t`, if within an hour."""
        if not self.times:
            return None
        i = bisect.bisect_left(self.times, t)
        if i >= len(self.times):
            return None
        if self.times[i] - t >= HOUR_S:
            return None
        return i

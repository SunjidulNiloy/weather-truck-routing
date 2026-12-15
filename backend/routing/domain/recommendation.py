"""Route risk summaries and the recommendation ordering from the brief.

Ordering ("Prefer"):
  1. fewest Severe miles
  2. fewest High miles
  3. lowest average risk
  4. shortest travel time
No Travel is not in that list, but a route that crosses No Travel conditions
must never beat one that doesn't, so No Travel miles are compared first.
Mileages are compared at 0.1-mile precision and average risk at 0.01, so
floating-point noise can't decide between two routes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .risk import RiskLevel


@dataclass(frozen=True)
class Segment:
    """A stretch of road with one risk level (None = no forecast available)."""

    miles: float
    level: RiskLevel | None


@dataclass(frozen=True)
class RiskSummary:
    miles_by_level: dict[RiskLevel, float]
    unknown_miles: float
    average_risk: float  # mile-weighted mean of level values 0 (Low) .. 4 (No Travel)
    max_level: RiskLevel | None

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


def summarize(segments: Sequence[Segment]) -> RiskSummary:
    by_level = {lvl: 0.0 for lvl in RiskLevel}
    unknown = 0.0
    for seg in segments:
        if seg.level is None:
            unknown += seg.miles
        else:
            by_level[seg.level] += seg.miles
    known = sum(by_level.values())
    avg = sum(int(lvl) * m for lvl, m in by_level.items()) / known if known > 0 else 0.0
    levels = [s.level for s in segments if s.level is not None and s.miles > 0]
    return RiskSummary(by_level, unknown, avg, max(levels) if levels else None)


@dataclass(frozen=True)
class Candidate:
    route_id: str
    name: str
    summary: RiskSummary
    duration_s: float


def sort_key(c: Candidate) -> tuple:
    s = c.summary
    return (
        round(s.miles(RiskLevel.NO_TRAVEL), 1),
        round(s.miles(RiskLevel.SEVERE), 1),
        round(s.miles(RiskLevel.HIGH), 1),
        round(s.average_risk, 2),
        round(c.duration_s),
    )


_CRITERIA = ("No Travel miles", "Severe miles", "High miles", "average risk", "travel time")


@dataclass
class Recommendation:
    ranking: list[str]  # route ids, best first
    best: str
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _fmt_duration(seconds: float) -> str:
    minutes = round(seconds / 60)
    h, m = divmod(minutes, 60)
    return f"{h} h {m:02d} min" if h else f"{m} min"


def _reason(best: Candidate, other: Candidate) -> str:
    kb, ko = sort_key(best), sort_key(other)
    for idx, (a, b) in enumerate(zip(kb, ko)):
        if a == b:
            continue
        criterion = _CRITERIA[idx]
        if idx == 4:
            return (
                f"Same weather risk as {other.name}, and {_fmt_duration(b - a)} faster "
                f"({_fmt_duration(a)} vs {_fmt_duration(b)})."
            )
        if idx == 3:
            return f"Lower average risk than {other.name} ({a:.2f} vs {b:.2f} on a 0-4 scale)."
        return f"Fewer {criterion} than {other.name} ({a:g} vs {b:g} mi)."
    return f"Ties with {other.name} on every criterion."


def recommend(candidates: Sequence[Candidate]) -> Recommendation:
    if not candidates:
        raise ValueError("No routes to rank")
    ranked = sorted(candidates, key=sort_key)
    best = ranked[0]
    rec = Recommendation(ranking=[c.route_id for c in ranked], best=best.route_id)
    rec.reasons = [_reason(best, other) for other in ranked[1:]]

    s = best.summary
    if s.miles(RiskLevel.NO_TRAVEL) > 0:
        rec.warnings.append(
            "Every route crosses No Travel conditions at this departure time. "
            "Delaying the trip is safer than any of these routes."
        )
    elif s.miles(RiskLevel.SEVERE) > 0:
        rec.warnings.append(
            f"Even the recommended route has {s.miles(RiskLevel.SEVERE):.0f} miles of Severe conditions."
        )
    if s.unknown_miles > 0:
        rec.warnings.append(f"{s.unknown_miles:.0f} miles fall outside the available forecast and are not scored.")
    return rec

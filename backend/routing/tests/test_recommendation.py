import pytest

from routing.domain.recommendation import Candidate, Segment, recommend, sort_key, summarize
from routing.domain.risk import RiskLevel as L


def cand(rid, duration_h=10, **miles):
    """Candidate with the given miles per level, e.g. severe=20, low=80."""
    segs = [Segment(m, L[name.upper()]) for name, m in miles.items() if name != "unknown"]
    if "unknown" in miles:
        segs.append(Segment(miles["unknown"], None))
    return Candidate(rid, f"Route {rid}", summarize(segs), duration_h * 3600)


class TestSummarize:
    def test_miles_and_weighted_average(self):
        s = summarize([Segment(50, L.LOW), Segment(25, L.HIGH), Segment(25, L.SEVERE)])
        assert s.miles(L.HIGH) == 25
        assert s.miles(L.MODERATE) == 0
        assert s.average_risk == pytest.approx((0 * 50 + 2 * 25 + 3 * 25) / 100)
        assert s.max_level == L.SEVERE

    def test_unknown_miles_are_excluded_from_average(self):
        s = summarize([Segment(10, L.HIGH), Segment(90, None)])
        assert s.unknown_miles == 90
        assert s.average_risk == 2
        assert s.max_level == L.HIGH

    def test_empty(self):
        s = summarize([])
        assert s.average_risk == 0 and s.max_level is None


class TestOrdering:
    def test_fewest_severe_miles_wins_over_everything_else(self):
        a = cand("A", duration_h=8, severe=10, low=90)
        b = cand("B", duration_h=12, severe=5, high=60, low=35)
        assert recommend([a, b]).best == "B"

    def test_then_fewest_high_miles(self):
        a = cand("A", duration_h=8, high=30, low=70)
        b = cand("B", duration_h=12, high=10, moderate=90)
        assert recommend([a, b]).best == "B"

    def test_then_lowest_average_risk(self):
        a = cand("A", duration_h=8, moderate=60, low=40)
        b = cand("B", duration_h=12, moderate=20, low=80)
        assert recommend([a, b]).best == "B"

    def test_then_shortest_travel_time(self):
        a = cand("A", duration_h=12, low=100)
        b = cand("B", duration_h=9, low=100)
        rec = recommend([a, b])
        assert rec.best == "B"
        assert "faster" in rec.reasons[0]

    def test_no_travel_is_worse_than_any_severe(self):
        a = cand("A", no_travel=1, low=99)
        b = cand("B", severe=80, low=20)
        rec = recommend([a, b])
        assert rec.best == "B"
        assert rec.warnings and "Severe" in rec.warnings[0]

    def test_all_routes_no_travel_warns_to_delay(self):
        rec = recommend([cand("A", no_travel=5, low=95), cand("B", no_travel=10, low=90)])
        assert rec.best == "A"
        assert "Delaying" in rec.warnings[0]

    def test_float_noise_does_not_decide(self):
        a = cand("A", duration_h=10, severe=10.00001, low=90)
        b = cand("B", duration_h=11, severe=10.0, low=90)
        assert recommend([a, b]).best == "A"  # same Severe miles at 0.1 mi -> faster wins

    def test_full_ranking_and_reason_names_the_deciding_criterion(self):
        rec = recommend(
            [
                cand("A", severe=20, low=80),
                cand("B", high=40, low=60),
                cand("C", high=10, low=90),
            ]
        )
        assert rec.ranking == ["C", "B", "A"]
        assert rec.reasons == [
            "Fewer High miles than Route B (10 vs 40 mi).",
            "Fewer Severe miles than Route A (0 vs 20 mi).",
        ]

    def test_unknown_miles_warning(self):
        rec = recommend([cand("A", low=50, unknown=50)])
        assert any("outside the available forecast" in w for w in rec.warnings)

    def test_sort_key_order(self):
        c = cand("A", duration_h=2, no_travel=1, severe=2, high=3, low=4)
        assert sort_key(c)[:3] == (1, 2, 3)

    def test_requires_candidates(self):
        with pytest.raises(ValueError):
            recommend([])

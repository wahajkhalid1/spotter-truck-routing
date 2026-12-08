import pytest

from routing.recommend import (
    ScoredCheckpoint,
    coverage,
    deciding_reason,
    rank_routes,
    recommend,
    score_route,
)
from routing.risk import RiskLevel

L, M, H, S, NT = RiskLevel


def checkpoints(*levels, spacing=25):
    return [ScoredCheckpoint(mile=i * spacing, level=level) for i, level in enumerate(levels)]


def route(route_id, levels, duration_s=3600, spacing=25):
    distance = (len(levels) - 1) * spacing
    return score_route(route_id, checkpoints(*levels, spacing=spacing), distance, duration_s)


def test_coverage_splits_distance_at_midpoints():
    cps = checkpoints(L, L, L, spacing=10)

    assert coverage(cps, 20) == [5, 10, 5]


def test_coverage_handles_short_final_leg():
    cps = [ScoredCheckpoint(0, L), ScoredCheckpoint(25, L), ScoredCheckpoint(30, L)]

    assert coverage(cps, 30) == [12.5, 15, 2.5]


def test_miles_by_level_sum_to_route_distance():
    score = route("a", [L, M, H, S, L])

    assert sum(score.miles_by_level.values()) == pytest.approx(100)
    assert score.miles_by_level[S] == 25
    assert score.miles_by_level[L] == 25


def test_average_risk_is_distance_weighted():
    score = route("a", [L, H, L], spacing=10)

    assert score.average_risk == pytest.approx(1.0)


def test_fewest_severe_miles_wins_over_speed():
    fast = route("fast", [L, S, L], duration_s=3000)
    slow = route("slow", [L, H, H], duration_s=5000)

    assert recommend([fast, slow]).route_id == "slow"


def test_high_miles_break_severe_tie():
    a = route("a", [L, H, H, L])
    b = route("b", [L, M, H, L])

    assert recommend([a, b]).route_id == "b"


def test_average_risk_breaks_high_tie():
    a = route("a", [M, M, L])
    b = route("b", [L, M, L])

    assert recommend([a, b]).route_id == "b"


def test_travel_time_breaks_full_tie():
    a = route("a", [L, L, L], duration_s=4000)
    b = route("b", [L, L, L], duration_s=3500)

    assert recommend([a, b]).route_id == "b"


def test_no_travel_ranks_below_any_amount_of_severe():
    blocked = route("blocked", [L, NT, L, L, L], duration_s=1000)
    stormy = route("stormy", [S, S, S, S, S], duration_s=9000)

    assert [s.route_id for s in rank_routes([blocked, stormy])] == ["stormy", "blocked"]


def test_all_blocked_routes_still_rank_but_are_not_passable():
    short_block = route("short", [L, NT, L, L, L])
    long_block = route("long", [NT, NT, L, L, L])

    best = recommend([long_block, short_block])

    assert best.route_id == "short"
    assert not best.passable


def test_clear_route_is_passable():
    assert route("clear", [L, M, S]).passable


def test_recommend_with_no_routes():
    assert recommend([]) is None


def test_route_without_checkpoints_is_rejected():
    with pytest.raises(ValueError):
        score_route("empty", [], 10, 100)


@pytest.mark.parametrize(
    ("a_levels", "b_levels", "a_time", "b_time", "expected"),
    [
        ([L, NT, L], [S, S, S], 100, 200, "no_travel"),
        ([L, S, L], [L, H, H], 100, 200, "severe"),
        ([L, H, L], [L, M, L], 100, 200, "high"),
        ([M, M, L], [L, M, L], 100, 200, "average_risk"),
        ([L, L, L], [L, L, L], 300, 200, "travel_time"),
        ([L, L, L], [L, L, L], 200, 200, "tie"),
    ],
)
def test_deciding_reason_names_the_first_rule_that_differs(
    a_levels, b_levels, a_time, b_time, expected
):
    ranked = rank_routes([route("a", a_levels, a_time), route("b", b_levels, b_time)])

    assert deciding_reason(ranked) == expected


def test_single_route_reason():
    assert deciding_reason([route("a", [L, L])]) == "only_route"

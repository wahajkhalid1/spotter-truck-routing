from dataclasses import dataclass, field

from .risk import RiskLevel


@dataclass(frozen=True)
class ScoredCheckpoint:
    mile: float
    level: RiskLevel


@dataclass
class RouteScore:
    route_id: str
    distance_mi: float
    duration_s: float
    miles_by_level: dict = field(default_factory=dict)
    average_risk: float = 0.0

    @property
    def passable(self):
        return self.miles_by_level[RiskLevel.NO_TRAVEL] == 0

    @property
    def sort_key(self):
        return (
            round(self.miles_by_level[RiskLevel.NO_TRAVEL], 1),
            round(self.miles_by_level[RiskLevel.SEVERE], 1),
            round(self.miles_by_level[RiskLevel.HIGH], 1),
            round(self.average_risk, 3),
            self.duration_s,
        )


def coverage(checkpoints, distance_mi):
    miles = [cp.mile for cp in checkpoints]
    bounds = [0.0]
    bounds += [(a + b) / 2 for a, b in zip(miles, miles[1:], strict=False)]
    bounds.append(distance_mi)
    return [end - start for start, end in zip(bounds, bounds[1:], strict=False)]


def score_route(route_id, checkpoints, distance_mi, duration_s):
    if not checkpoints:
        raise ValueError("a route needs at least one checkpoint to be scored")

    ordered = sorted(checkpoints, key=lambda cp: cp.mile)
    miles_by_level = dict.fromkeys(RiskLevel, 0.0)
    weighted = 0.0

    for checkpoint, miles in zip(ordered, coverage(ordered, distance_mi), strict=True):
        miles_by_level[checkpoint.level] += miles
        weighted += int(checkpoint.level) * miles

    return RouteScore(
        route_id=route_id,
        distance_mi=distance_mi,
        duration_s=duration_s,
        miles_by_level=miles_by_level,
        average_risk=weighted / distance_mi if distance_mi else 0.0,
    )


def rank_routes(scores):
    return sorted(scores, key=lambda score: score.sort_key)


def recommend(scores):
    ranked = rank_routes(scores)
    return ranked[0] if ranked else None


REASONS = ("no_travel", "severe", "high", "average_risk", "travel_time")


def deciding_reason(ranked):
    if len(ranked) < 2:
        return "only_route"
    best, runner_up = ranked[0].sort_key, ranked[1].sort_key
    for reason, ours, theirs in zip(REASONS, best, runner_up, strict=True):
        if ours != theirs:
            return reason
    return "tie"

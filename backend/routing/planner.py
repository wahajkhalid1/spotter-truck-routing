from dataclasses import dataclass
from datetime import timedelta

from .geo import build_track, haversine_mi, sample_checkpoints, track_from_spans
from .providers import ROUTE_COUNT, cached, get_provider
from .recommend import ScoredCheckpoint, deciding_reason, rank_routes, score_route
from .risk import RiskLevel, assess, score
from .weather import OpenMeteo, check_window, floor_hour, forecast_for

ROUTE_IDS = "ABCDEFG"
HEATMAP_HOURS = 48
CORRIDOR_STEP_MI = 15
CORRIDOR_GRID = 0.5
DISPLAY_STEP_MI = 0.5


@dataclass(frozen=True)
class TripRequest:
    origin: str
    destination: str
    departure: object
    load_lb: int
    interval_mi: int


def resolve_trip(trip, provider=None):
    provider = provider or get_provider()
    origin = cached(
        f"geo:{provider.name}:{trip.origin.lower()}", lambda: provider.geocode(trip.origin)
    )
    destination = cached(
        f"geo:{provider.name}:{trip.destination.lower()}",
        lambda: provider.geocode(trip.destination),
    )
    key = (
        f"routes:{provider.name}:{origin.lat},{origin.lng}:{destination.lat},{destination.lng}"
        f":{trip.departure.isoformat()}:{trip.load_lb}"
    )
    raw_routes = cached(
        key, lambda: provider.routes(origin, destination, trip.departure, trip.load_lb)
    )
    tracks = [
        track_from_spans(raw.coords, raw.spans, raw.duration_s)
        if raw.spans
        else build_track(raw.coords, raw.duration_s)
        for raw in raw_routes
    ]
    return provider, origin, destination, raw_routes, tracks


def thin(track, step_mi=DISPLAY_STEP_MI):
    kept = [track[0]]
    for point in track[1:-1]:
        if point.mile - kept[-1].mile >= step_mi:
            kept.append(point)
    kept.append(track[-1])
    return [[round(p.lng, 5), round(p.lat, 5)] for p in kept]


def plan_trip(trip, weather=None, provider=None):
    provider, origin, destination, raw_routes, tracks = resolve_trip(trip, provider)
    if not raw_routes:
        return place_payload(provider.name, origin, destination) | {
            "routes": [],
            "recommended_id": None,
            "notice": "No truck route was found between these places.",
        }

    longest = max(raw.duration_s for raw in raw_routes)
    arrival_limit = trip.departure + timedelta(seconds=longest)
    check_window(trip.departure, arrival_limit)

    sampled = [sample_checkpoints(track, trip.interval_mi) for track in tracks]
    locations = [(cp.lat, cp.lng) for checkpoints in sampled for cp in checkpoints]
    forecasts = (weather or OpenMeteo()).forecasts(locations, trip.departure, arrival_limit)

    routes = []
    scores = []
    for route_id, raw, track, checkpoints in zip(
        ROUTE_IDS, raw_routes, tracks, sampled, strict=False
    ):
        points = []
        for cp in checkpoints:
            eta = cp.eta(trip.departure)
            forecast = forecast_for(forecasts, cp.lat, cp.lng)
            conditions = forecast.conditions_at(eta)
            result = assess(conditions, trip.load_lb)
            points.append(
                {
                    "mile": round(cp.mile, 1),
                    "lat": round(cp.lat, 5),
                    "lng": round(cp.lng, 5),
                    "eta": eta.isoformat(),
                    "level": int(result.level),
                    "label": result.level.label,
                    "drivers": result.drivers,
                    "wind_mph": round(conditions.wind_mph, 1),
                    "gust_mph": round(forecast.gust_at(eta), 1),
                    "rain_in_hr": round(conditions.rain_in_hr, 2),
                    "snow_in_hr": round(conditions.snow_in_hr, 2),
                }
            )

        scored = [
            ScoredCheckpoint(cp.mile, RiskLevel(p["level"]))
            for cp, p in zip(checkpoints, points, strict=True)
        ]
        route_score = score_route(route_id, scored, track[-1].mile, raw.duration_s)
        scores.append(route_score)
        routes.append(
            {
                "id": route_id,
                "distance_mi": round(raw.distance_mi, 1),
                "duration_s": round(raw.duration_s),
                "arrival": (trip.departure + timedelta(seconds=raw.duration_s)).isoformat(),
                "geometry": thin(track),
                "checkpoints": points,
                "summary": summary_payload(route_score),
            }
        )

    ranked = rank_routes(scores)
    rank_of = {s.route_id: i + 1 for i, s in enumerate(ranked)}
    best = ranked[0]
    for route in routes:
        route["rank"] = rank_of[route["id"]]
        route["recommended"] = route["id"] == best.route_id
    routes.sort(key=lambda r: r["rank"])

    notice = None
    if not best.passable:
        notice = "Every route crosses No Travel conditions. Consider a later departure."
    elif len(routes) < ROUTE_COUNT:
        notice = f"The router found {len(routes)} of {ROUTE_COUNT} route options for this trip."

    source = raw_routes[0].source or provider.name
    return place_payload(source, origin, destination) | {
        "departure": trip.departure.isoformat(),
        "load_lb": trip.load_lb,
        "interval_mi": trip.interval_mi,
        "routes": routes,
        "recommended_id": best.route_id,
        "reason": deciding_reason(ranked),
        "notice": notice,
    }


def summary_payload(route_score):
    miles = {level.name.lower(): round(m, 1) for level, m in route_score.miles_by_level.items()}
    worst = max((lvl for lvl, m in route_score.miles_by_level.items() if m > 0), default=0)
    return {
        "miles_by_level": miles,
        "average_risk": round(route_score.average_risk, 2),
        "worst_level": int(worst),
        "passable": route_score.passable,
    }


def place_payload(source, origin, destination):
    return {
        "provider": source,
        "origin": {"label": origin.label, "lat": origin.lat, "lng": origin.lng},
        "destination": {"label": destination.label, "lat": destination.lat, "lng": destination.lng},
    }


def corridor_cells(tracks, step_mi=CORRIDOR_STEP_MI, grid=CORRIDOR_GRID):
    cells = set()
    for track in tracks:
        last = None
        for point in track:
            if last and haversine_mi(last.lat, last.lng, point.lat, point.lng) < step_mi:
                continue
            last = point
            row, col = round(point.lat / grid), round(point.lng / grid)
            for dr, dc in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                cells.add((row + dr, col + dc))
        end = track[-1]
        cells.add((round(end.lat / grid), round(end.lng / grid)))
    return sorted((round(r * grid, 4), round(c * grid, 4)) for r, c in cells)


def corridor_heatmap(trip, weather=None, provider=None):
    _, _, _, _, tracks = resolve_trip(trip, provider)
    start = floor_hour(trip.departure)
    end = start + timedelta(hours=HEATMAP_HOURS)
    check_window(trip.departure, end)

    cells = corridor_cells(tracks)
    forecasts = (weather or OpenMeteo()).forecasts(cells, start, end)
    frames = []
    for hour in range(HEATMAP_HOURS + 1):
        when = start + timedelta(hours=hour)
        frames.append(
            [
                round(score(forecast_for(forecasts, lat, lng).conditions_at(when), trip.load_lb), 2)
                for lat, lng in cells
            ]
        )

    return {
        "start": start.isoformat(),
        "hours": HEATMAP_HOURS,
        "points": [[lng, lat] for lat, lng in cells],
        "frames": frames,
    }

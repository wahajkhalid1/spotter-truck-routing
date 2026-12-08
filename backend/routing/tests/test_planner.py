from datetime import UTC, datetime, timedelta

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from routing import views
from routing.planner import TripRequest, corridor_cells, corridor_heatmap, plan_trip
from routing.providers import Place, PlaceNotFound, RawRoute
from routing.risk import Conditions
from routing.weather import HourlyForecast, floor_hour, snap

DEPARTURE = floor_hour(datetime.now(UTC)) + timedelta(hours=2)


def line(lng, lat_from=32.0, lat_to=35.0, steps=30):
    return [(lat_from + (lat_to - lat_from) * i / steps, lng) for i in range(steps + 1)]


class FakeProvider:
    name = "fake"

    def __init__(self, routes=None):
        self.calls = 0
        self.raw = (
            routes
            if routes is not None
            else [
                RawRoute(line(-97.0), [], 207, 4 * 3600),
                RawRoute(line(-96.0), [], 215, 5 * 3600),
                RawRoute(line(-98.0), [], 230, 6 * 3600),
            ]
        )

    def geocode(self, text):
        if text == "atlantis":
            raise PlaceNotFound("could not find 'atlantis'")
        return Place(text.title(), 32.0, -97.0)

    def routes(self, origin, destination, departure, load_lb):
        self.calls += 1
        return self.raw


class FakeWeather:
    def __init__(self, conditions_for):
        self.conditions_for = conditions_for
        self.requested = []

    def forecasts(self, locations, start, end):
        self.requested.append(len(locations))
        found = {}
        for lat, lng in locations:
            c = self.conditions_for(lat, lng)
            hours = 96
            found[snap(lat, lng)] = HourlyForecast(
                start=floor_hour(start),
                wind_mph=[c.wind_mph] * hours,
                gust_mph=[c.wind_mph + 10] * hours,
                rain_in=[c.rain_in_hr] * hours,
                snow_in=[c.snow_in_hr] * hours,
            )
        return found


def windy_on_direct_route(lat, lng):
    if abs(lng + 97.0) < 0.2 and 33.0 <= lat <= 34.0:
        return Conditions(wind_mph=40, rain_in_hr=0, snow_in_hr=0)
    return Conditions(wind_mph=5, rain_in_hr=0, snow_in_hr=0)


def trip(**overrides):
    values = {
        "origin": "dallas",
        "destination": "oklahoma city",
        "departure": DEPARTURE,
        "load_lb": 20_000,
        "interval_mi": 10,
    }
    return TripRequest(**(values | overrides))


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()


def test_plan_prefers_calm_route_over_faster_windy_one():
    result = plan_trip(trip(), FakeWeather(windy_on_direct_route), FakeProvider())

    assert [r["id"] for r in result["routes"]] == ["B", "C", "A"]
    assert result["recommended_id"] == "B"
    assert result["reason"] == "travel_time"
    direct = next(r for r in result["routes"] if r["id"] == "A")
    assert direct["summary"]["miles_by_level"]["high"] > 0
    assert direct["summary"]["worst_level"] == 2
    assert result["notice"] is None


def test_heavy_load_turns_high_wind_into_severe():
    result = plan_trip(trip(load_lb=45_000), FakeWeather(windy_on_direct_route), FakeProvider())

    direct = next(r for r in result["routes"] if r["id"] == "A")
    assert direct["summary"]["miles_by_level"]["severe"] > 0
    assert {cp["label"] for cp in direct["checkpoints"]} == {"Low", "Severe"}


def test_checkpoints_carry_eta_and_conditions():
    result = plan_trip(trip(interval_mi=50), FakeWeather(windy_on_direct_route), FakeProvider())

    first = result["routes"][0]["checkpoints"][0]
    assert first["mile"] == 0
    assert first["eta"] == DEPARTURE.isoformat()
    assert {"wind_mph", "gust_mph", "rain_in_hr", "snow_in_hr", "drivers"} <= first.keys()


def test_interval_change_reuses_cached_routes():
    provider = FakeProvider()
    weather = FakeWeather(windy_on_direct_route)

    plan_trip(trip(interval_mi=10), weather, provider)
    plan_trip(trip(interval_mi=50), weather, provider)

    assert provider.calls == 1


def test_fewer_routes_than_requested_is_reported():
    provider = FakeProvider(routes=[RawRoute(line(-96.0), [], 215, 5 * 3600)])

    result = plan_trip(trip(), FakeWeather(windy_on_direct_route), provider)

    assert len(result["routes"]) == 1
    assert "1 of 3" in result["notice"]


def test_all_routes_blocked_is_reported():
    storm = FakeWeather(lambda lat, lng: Conditions(wind_mph=60, rain_in_hr=0, snow_in_hr=0))

    result = plan_trip(trip(), storm, FakeProvider())

    assert "No Travel" in result["notice"]
    assert not result["routes"][0]["summary"]["passable"]


def test_corridor_cells_cover_both_sides_of_the_route():
    from routing.geo import build_track

    cells = corridor_cells([build_track(line(-97.0), 3600)])

    lngs = {lng for _, lng in cells}
    assert {-97.5, -97.0, -96.5} <= lngs


def test_heatmap_has_a_frame_per_hour():
    result = corridor_heatmap(trip(), FakeWeather(windy_on_direct_route), FakeProvider())

    assert result["hours"] == 48
    assert len(result["frames"]) == 49
    assert all(len(frame) == len(result["points"]) for frame in result["frames"])
    assert max(max(frame) for frame in result["frames"]) >= 2


@pytest.fixture
def api(monkeypatch):
    provider = FakeProvider()
    weather = FakeWeather(windy_on_direct_route)
    monkeypatch.setattr(views, "plan_trip", lambda t: plan_trip(t, weather, provider))
    monkeypatch.setattr(views, "corridor_heatmap", lambda t: corridor_heatmap(t, weather, provider))
    return APIClient()


def body(**overrides):
    values = {
        "origin": "Dallas, TX",
        "destination": "Oklahoma City, OK",
        "departure": DEPARTURE.isoformat(),
        "load_lb": 30000,
        "interval_mi": 25,
    }
    return values | overrides


def test_plan_endpoint(api):
    response = api.post("/api/plan/", body(), format="json")

    assert response.status_code == 200
    assert response.json()["recommended_id"] == "B"


def test_plan_endpoint_validates_input(api):
    response = api.post("/api/plan/", body(interval_mi=30, load_lb=0), format="json")

    assert response.status_code == 400
    assert {"interval_mi", "load_lb"} <= response.json().keys()


def test_same_origin_and_destination_is_rejected(api):
    response = api.post("/api/plan/", body(destination="dallas, tx"), format="json")

    assert response.status_code == 400


def test_unknown_place_is_a_clear_error(api):
    response = api.post("/api/plan/", body(origin="atlantis"), format="json")

    assert response.status_code == 400
    assert "atlantis" in response.json()["detail"]


def test_departure_in_the_past_is_rejected(api):
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()

    response = api.post("/api/plan/", body(departure=past), format="json")

    assert response.status_code == 422


def test_corridor_endpoint(api):
    response = api.post("/api/corridor/", body(), format="json")

    assert response.status_code == 200
    assert len(response.json()["frames"]) == 49

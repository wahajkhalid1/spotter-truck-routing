from datetime import UTC, datetime

import flexpolyline
import httpx
import pytest

from routing.providers import (
    Here,
    OpenRouting,
    Place,
    PlaceNotFound,
    ProviderError,
    parse_here_route,
)

DALLAS = Place("Dallas, TX", 32.7767, -96.797)
DENVER = Place("Denver, CO", 39.7392, -104.9903)
DEPARTURE = datetime(2026, 12, 9, 14, 0, tzinfo=UTC)


def here_section(points, length, duration, spans=None):
    section = {
        "polyline": flexpolyline.encode(points),
        "summary": {"length": length, "duration": duration},
    }
    if spans is not None:
        section["spans"] = spans
    return section


def here_route(offset=0.0):
    points = [(32.7 + offset, -96.8), (33.5 + offset, -97.5), (34.2 + offset, -98.4)]
    spans = [{"offset": 0, "duration": 1800, "length": 50000}, {"offset": 1, "duration": 2400}]
    return {"sections": [here_section(points, 120000, 4200, spans)]}


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_here_request_uses_truck_mode_and_weight_in_kg():
    seen = {}

    def handler(request):
        seen.update(request.url.params)
        return httpx.Response(200, json={"routes": [here_route(i * 0.1) for i in range(4)]})

    routes = Here("key", mock_client(handler)).routes(DALLAS, DENVER, DEPARTURE, 40_000)

    assert len(routes) == 3
    assert seen["transportMode"] == "truck"
    assert seen["vehicle[grossWeight]"] == "18144"
    assert seen["departureTime"] == "2026-12-09T14:00:00Z"
    assert seen["spans"] == "duration,length"
    assert seen["alternatives"] == "3"


def test_here_route_keeps_span_timing_and_converts_units():
    route = parse_here_route(here_route())

    assert len(route.coords) == 3
    assert route.spans == [(0, 1800), (1, 2400)]
    assert route.distance_mi == pytest.approx(74.56, abs=0.01)
    assert route.duration_s == 4200


def test_here_multi_section_route_joins_polylines_and_offsets():
    first = here_section([(30.0, -95.0), (30.5, -95.5)], 70000, 3000)
    second = here_section(
        [(30.5, -95.5), (31.0, -96.0), (31.5, -96.5)],
        90000,
        4000,
        [{"offset": 0, "duration": 1000}, {"offset": 1, "duration": 3000}],
    )

    route = parse_here_route({"sections": [first, second]})

    assert len(route.coords) == 4
    assert route.spans == [(0, 3000), (1, 1000), (2, 3000)]
    assert route.duration_s == 7000


def test_here_geocode_reads_first_item():
    def handler(request):
        assert request.url.params["in"] == "countryCode:USA,CAN,MEX"
        item = {"title": "Dallas, TX, United States", "position": {"lat": 32.78, "lng": -96.8}}
        return httpx.Response(200, json={"items": [item]})

    place = Here("key", mock_client(handler)).geocode("dallas")

    assert place == Place("Dallas, TX, United States", 32.78, -96.8)


def test_here_geocode_with_no_match():
    client = mock_client(lambda r: httpx.Response(200, json={"items": []}))

    with pytest.raises(PlaceNotFound):
        Here("key", client).geocode("nowhere at all")


def test_provider_errors_do_not_leak_the_key():
    client = mock_client(lambda r: httpx.Response(401))

    with pytest.raises(ProviderError) as error:
        Here("secret-key", client).routes(DALLAS, DENVER, DEPARTURE, 30_000)

    assert "secret-key" not in str(error.value)


def test_osrm_route_uses_segment_durations():
    def handler(request):
        route = {
            "distance": 160934.4,
            "duration": 6000,
            "geometry": {"coordinates": [[-96.8, 32.7], [-97.5, 33.5], [-98.4, 34.2]]},
            "legs": [{"annotation": {"duration": [2500, 3500]}}],
        }
        return httpx.Response(200, json={"code": "Ok", "routes": [route, route]})

    routes = OpenRouting(mock_client(handler)).routes(DALLAS, DENVER, DEPARTURE, 30_000)

    assert len(routes) == 2
    assert routes[0].coords[0] == (32.7, -96.8)
    assert routes[0].spans == [(0, 2500), (1, 3500)]
    assert routes[0].distance_mi == pytest.approx(100)


def test_keyless_geocode_reads_nominatim():
    def handler(request):
        assert request.url.params["countrycodes"] == "us,ca,mx"
        return httpx.Response(
            200,
            json=[
                {"display_name": "Dallas, Texas, United States", "lat": "32.77", "lon": "-96.79"}
            ],
        )

    place = OpenRouting(mock_client(handler)).geocode("Dallas, TX")

    assert place == Place("Dallas, Texas, United States", 32.77, -96.79)

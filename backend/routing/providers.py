import hashlib
from dataclasses import dataclass
from datetime import UTC

import flexpolyline
import httpx
from django.conf import settings
from django.core.cache import cache

METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237
ROUTE_COUNT = 3
CACHE_SECONDS = 30 * 60

HERE_ROUTES_URL = "https://router.hereapi.com/v8/routes"
HERE_GEOCODE_URL = "https://geocode.search.hereapi.com/v1/geocode"
HERE_AUTOCOMPLETE_URL = "https://autocomplete.search.hereapi.com/v1/autocomplete"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
VALHALLA_URL = "https://valhalla1.openstreetmap.de/route"
VALHALLA_DISTANCE_LIMIT = 154
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "spotter-route-planner/0.1"


class ProviderError(Exception):
    pass


class PlaceNotFound(ProviderError):
    pass


class RouteTooLong(ProviderError):
    pass


@dataclass(frozen=True)
class Place:
    label: str
    lat: float
    lng: float


@dataclass(frozen=True)
class RawRoute:
    coords: list
    spans: list
    distance_mi: float
    duration_s: float
    source: str = ""


def _post(client, url, body):
    try:
        response = client.post(url, json=body, headers={"User-Agent": USER_AGENT})
    except httpx.HTTPError as exc:
        raise ProviderError(f"{httpx.URL(url).host} did not respond") from exc
    return response


def _get(client, url, params):
    try:
        response = client.get(url, params=params, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise ProviderError(f"{httpx.URL(url).host} returned {exc.response.status_code}") from exc
    except httpx.HTTPError as exc:
        raise ProviderError(f"{httpx.URL(url).host} did not respond") from exc
    return response.json()


class Here:
    name = "here"

    def __init__(self, api_key, client=None):
        self.api_key = api_key
        self.client = client or httpx.Client(timeout=20)

    def geocode(self, text):
        data = _get(
            self.client,
            HERE_GEOCODE_URL,
            {"q": text, "in": "countryCode:USA,CAN,MEX", "limit": 1, "apiKey": self.api_key},
        )
        items = data.get("items") or []
        if not items:
            raise PlaceNotFound(f"could not find {text!r}")
        item = items[0]
        return Place(item["title"], item["position"]["lat"], item["position"]["lng"])

    def suggest(self, text):
        data = _get(
            self.client,
            HERE_AUTOCOMPLETE_URL,
            {"q": text, "in": "countryCode:USA,CAN,MEX", "limit": 5, "apiKey": self.api_key},
        )
        return [item["address"]["label"] for item in data.get("items", [])]

    def routes(self, origin, destination, departure, load_lb):
        params = {
            "transportMode": "truck",
            "origin": f"{origin.lat},{origin.lng}",
            "destination": f"{destination.lat},{destination.lng}",
            "departureTime": departure.astimezone(UTC).isoformat().replace("+00:00", "Z"),
            "alternatives": ROUTE_COUNT,
            "return": "polyline,summary",
            "spans": "duration,length",
            "vehicle[grossWeight]": round(load_lb * KG_PER_LB),
            "apiKey": self.api_key,
        }
        data = _get(self.client, HERE_ROUTES_URL, params)
        return [parse_here_route(route) for route in data.get("routes", [])][:ROUTE_COUNT]


def parse_here_route(route):
    coords = []
    spans = []
    distance_m = 0
    duration_s = 0

    for section in route["sections"]:
        points = [(lat, lng) for lat, lng, *_ in flexpolyline.decode(section["polyline"])]
        base = len(coords) - 1 if coords else 0
        coords.extend(points[1:] if coords else points)
        whole = [{"offset": 0, "duration": section["summary"]["duration"]}]
        section_spans = section.get("spans") or whole
        spans.extend((base + span["offset"], span.get("duration", 0)) for span in section_spans)
        distance_m += section["summary"]["length"]
        duration_s += section["summary"]["duration"]

    return RawRoute(coords, spans, distance_m / METERS_PER_MILE, duration_s)


class OpenRouting:
    name = "open"

    def __init__(self, client=None):
        self.client = client or httpx.Client(timeout=20)

    def geocode(self, text):
        data = _get(
            self.client,
            NOMINATIM_URL,
            {"q": text, "format": "jsonv2", "limit": 1, "countrycodes": "us,ca,mx"},
        )
        if not data:
            raise PlaceNotFound(f"could not find {text!r}")
        return Place(data[0]["display_name"], float(data[0]["lat"]), float(data[0]["lon"]))

    def suggest(self, text):
        return []

    def routes(self, origin, destination, departure, load_lb):
        try:
            return self.truck_routes(origin, destination, load_lb)
        except RouteTooLong:
            return self.car_routes(origin, destination)

    def truck_routes(self, origin, destination, load_lb):
        body = {
            "locations": [
                {"lat": origin.lat, "lon": origin.lng},
                {"lat": destination.lat, "lon": destination.lng},
            ],
            "costing": "truck",
            "costing_options": {"truck": {"weight": round(load_lb * KG_PER_LB / 1000, 2)}},
            "alternates": ROUTE_COUNT - 1,
            "units": "miles",
            "directions_type": "maneuvers",
        }
        response = _post(self.client, VALHALLA_URL, body)
        data = response.json()
        if data.get("error_code") == VALHALLA_DISTANCE_LIMIT:
            raise RouteTooLong()
        if response.status_code != 200:
            raise ProviderError(f"valhalla returned {response.status_code}")
        trips = [data["trip"]] + [alt["trip"] for alt in data.get("alternates", [])]
        return [parse_valhalla_trip(trip) for trip in trips][:ROUTE_COUNT]

    def car_routes(self, origin, destination):
        url = f"{OSRM_URL}/{origin.lng},{origin.lat};{destination.lng},{destination.lat}"
        data = _get(
            self.client,
            url,
            {
                "alternatives": ROUTE_COUNT,
                "overview": "full",
                "geometries": "geojson",
                "annotations": "duration",
            },
        )
        return [parse_osrm_route(route) for route in data.get("routes", [])][:ROUTE_COUNT]


def parse_osrm_route(route):
    coords = [(lat, lng) for lng, lat in route["geometry"]["coordinates"]]
    durations = [d for leg in route["legs"] for d in leg["annotation"]["duration"]]
    spans = [(i, duration) for i, duration in enumerate(durations)]
    return RawRoute(
        coords, spans, route["distance"] / METERS_PER_MILE, route["duration"], source="osrm"
    )


def decode_polyline6(encoded):
    coords = []
    index = lat = lng = 0
    while index < len(encoded):
        values = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            values.append(~(result >> 1) if result & 1 else result >> 1)
        lat += values[0]
        lng += values[1]
        coords.append((lat / 1e6, lng / 1e6))
    return coords


def parse_valhalla_trip(trip):
    coords = []
    spans = []
    for leg in trip["legs"]:
        base = len(coords) - 1 if coords else 0
        points = decode_polyline6(leg["shape"])
        coords.extend(points[1:] if coords else points)
        spans.extend((base + m["begin_shape_index"], m["time"]) for m in leg["maneuvers"])
    summary = trip["summary"]
    return RawRoute(coords, spans, summary["length"], summary["time"], source="valhalla")


def get_provider():
    if settings.HERE_API_KEY:
        return Here(settings.HERE_API_KEY)
    return OpenRouting()


def cached(key, producer):
    digest = hashlib.sha256(key.encode()).hexdigest()
    value = cache.get(digest)
    if value is None:
        value = producer()
        cache.set(digest, value, CACHE_SECONDS)
    return value

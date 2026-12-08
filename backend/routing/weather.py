from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import httpx
from django.core.cache import cache

from .risk import Conditions

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
HOURLY_FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")
FORECAST_HORIZON = timedelta(days=15)
GRID_DEGREES = 0.05
BATCH_SIZE = 50
CACHE_SECONDS = 30 * 60


class WeatherUnavailable(Exception):
    pass


@dataclass(frozen=True)
class HourlyForecast:
    start: datetime
    wind_mph: list
    gust_mph: list
    rain_in: list
    snow_in: list

    def _value(self, values, when):
        index = int((when - self.start) / timedelta(hours=1))
        if not 0 <= index < len(values):
            raise WeatherUnavailable(f"no forecast for {when.isoformat()}")
        return values[index] or 0.0

    def conditions_at(self, when):
        nearest = floor_hour(when + timedelta(minutes=30))
        ending = ceil_hour(when)
        return Conditions(
            wind_mph=self._value(self.wind_mph, nearest),
            rain_in_hr=self._value(self.rain_in, ending),
            snow_in_hr=self._value(self.snow_in, ending),
        )

    def gust_at(self, when):
        return self._value(self.gust_mph, floor_hour(when + timedelta(minutes=30)))


def floor_hour(when):
    return when.replace(minute=0, second=0, microsecond=0)


def ceil_hour(when):
    floored = floor_hour(when)
    return floored if floored == when else floored + timedelta(hours=1)


def snap(lat, lng):
    return (
        round(round(lat / GRID_DEGREES) * GRID_DEGREES, 4),
        round(round(lng / GRID_DEGREES) * GRID_DEGREES, 4),
    )


def check_window(start, end, now=None):
    now = now or datetime.now(UTC)
    if start < floor_hour(now) - timedelta(hours=1):
        raise WeatherUnavailable("departure time is in the past")
    if end > now + FORECAST_HORIZON:
        raise WeatherUnavailable("forecasts only reach 15 days ahead")


def parse_forecast(payload):
    hourly = payload["hourly"]
    start = datetime.fromisoformat(hourly["time"][0]).replace(tzinfo=UTC)
    rain = [(r or 0.0) + (s or 0.0) for r, s in zip(hourly["rain"], hourly["showers"], strict=True)]
    return HourlyForecast(
        start=start,
        wind_mph=hourly["wind_speed_10m"],
        gust_mph=hourly["wind_gusts_10m"],
        rain_in=rain,
        snow_in=hourly["snowfall"],
    )


class OpenMeteo:
    def __init__(self, client=None):
        self.client = client or httpx.Client(timeout=20)

    def forecasts(self, locations, start, end):
        first_day = floor_hour(start).date()
        last_day = ceil_hour(end).date()
        keys = {snap(lat, lng) for lat, lng in locations}
        found = {}
        missing = []

        for key in keys:
            cached = cache.get(self._cache_key(key, first_day, last_day))
            if cached:
                found[key] = cached
            else:
                missing.append(key)

        for i in range(0, len(missing), BATCH_SIZE):
            batch = missing[i : i + BATCH_SIZE]
            for key, forecast in zip(batch, self._fetch(batch, first_day, last_day), strict=True):
                cache.set(self._cache_key(key, first_day, last_day), forecast, CACHE_SECONDS)
                found[key] = forecast

        return found

    def _fetch(self, batch, first_day, last_day):
        params = {
            "latitude": ",".join(str(lat) for lat, _ in batch),
            "longitude": ",".join(str(lng) for _, lng in batch),
            "hourly": ",".join(HOURLY_FIELDS),
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timezone": "GMT",
            "start_date": first_day.isoformat(),
            "end_date": last_day.isoformat(),
        }
        try:
            response = self.client.get(FORECAST_URL, params=params)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WeatherUnavailable("weather service did not respond") from exc

        payload = response.json()
        payloads = payload if isinstance(payload, list) else [payload]
        return [parse_forecast(item) for item in payloads]

    @staticmethod
    def _cache_key(key, first_day, last_day):
        return f"wx:{key[0]}:{key[1]}:{first_day}:{last_day}"


def forecast_for(forecasts, lat, lng):
    return forecasts[snap(lat, lng)]

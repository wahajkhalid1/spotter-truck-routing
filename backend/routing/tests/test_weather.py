from datetime import UTC, datetime, timedelta

import httpx
import pytest
from django.core.cache import cache

from routing.weather import (
    OpenMeteo,
    WeatherUnavailable,
    check_window,
    parse_forecast,
    snap,
)

START = datetime(2026, 12, 9, 0, 0, tzinfo=UTC)


def hourly_payload(lat=40.0, lng=-100.0, hours=48, **series):
    times = [(START + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M") for h in range(hours)]
    blank = [0.0] * hours
    return {
        "latitude": lat,
        "longitude": lng,
        "hourly": {
            "time": times,
            "wind_speed_10m": series.get("wind", blank),
            "wind_gusts_10m": series.get("gust", blank),
            "rain": series.get("rain", blank),
            "showers": series.get("showers", blank),
            "snowfall": series.get("snow", blank),
        },
    }


def ramp(hours=48):
    return [float(h) for h in range(hours)]


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()


def test_wind_uses_nearest_hour():
    forecast = parse_forecast(hourly_payload(wind=ramp()))

    assert forecast.conditions_at(START + timedelta(hours=5, minutes=20)).wind_mph == 5
    assert forecast.conditions_at(START + timedelta(hours=5, minutes=40)).wind_mph == 6


def test_precipitation_uses_the_hour_ending_after_arrival():
    forecast = parse_forecast(hourly_payload(rain=ramp(), snow=ramp()))

    mid_hour = forecast.conditions_at(START + timedelta(hours=5, minutes=10))
    on_the_hour = forecast.conditions_at(START + timedelta(hours=5))

    assert mid_hour.rain_in_hr == 6
    assert mid_hour.snow_in_hr == 6
    assert on_the_hour.rain_in_hr == 5


def test_showers_count_as_rain():
    forecast = parse_forecast(hourly_payload(rain=[0.2] * 48, showers=[0.35] * 48))

    assert forecast.conditions_at(START + timedelta(hours=3)).rain_in_hr == pytest.approx(0.55)


def test_missing_values_read_as_zero():
    rain = [None] * 48
    forecast = parse_forecast(hourly_payload(rain=rain, showers=rain))

    assert forecast.conditions_at(START + timedelta(hours=2)).rain_in_hr == 0


def test_arrival_outside_forecast_is_an_error():
    forecast = parse_forecast(hourly_payload(hours=12))

    with pytest.raises(WeatherUnavailable):
        forecast.conditions_at(START + timedelta(hours=30))


def test_window_rejects_past_and_far_future():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)

    with pytest.raises(WeatherUnavailable):
        check_window(now - timedelta(hours=3), now, now=now)
    with pytest.raises(WeatherUnavailable):
        check_window(now, now + timedelta(days=16), now=now)
    check_window(now + timedelta(days=2), now + timedelta(days=3), now=now)


def test_client_batches_dedupes_and_caches():
    calls = []

    def handler(request):
        lats = request.url.params["latitude"].split(",")
        lngs = request.url.params["longitude"].split(",")
        calls.append(len(lats))
        assert request.url.params["precipitation_unit"] == "inch"
        assert request.url.params["wind_speed_unit"] == "mph"
        body = [hourly_payload(float(a), float(b)) for a, b in zip(lats, lngs, strict=True)]
        return httpx.Response(200, json=body if len(body) > 1 else body[0])

    client = OpenMeteo(httpx.Client(transport=httpx.MockTransport(handler)))
    points = [(40.0 + i * 0.1, -100.0) for i in range(60)] + [(40.001, -100.001)]
    end = START + timedelta(hours=10)

    first = client.forecasts(points, START, end)
    second = client.forecasts(points, START, end)

    assert len(first) == 60
    assert calls == [50, 10]
    assert second.keys() == first.keys()


def test_client_reports_service_errors():
    client = OpenMeteo(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503))))

    with pytest.raises(WeatherUnavailable):
        client.forecasts([(40.0, -100.0)], START, START + timedelta(hours=2))


def test_snap_groups_nearby_points():
    assert snap(40.012, -100.024) == snap(39.99, -99.99)

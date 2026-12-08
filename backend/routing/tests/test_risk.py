import pytest

from routing.risk import Conditions, RiskLevel, assess, score, wind_level

L, M, H, S, NT = RiskLevel


def calm(**overrides):
    values = {"wind_mph": 0.0, "rain_in_hr": 0.0, "snow_in_hr": 0.0, **overrides}
    return Conditions(**values)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, NT)],
)
def test_wind_bands(mph, expected):
    assert wind_level(mph) == expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0.0, L),
        (0.09, L),
        (0.10, M),
        (0.24, M),
        (0.25, H),
        (0.49, H),
        (0.50, S),
        (1.00, S),
        (1.01, NT),
    ],
)
def test_rain_bands(rate, expected):
    assert assess(calm(rain_in_hr=rate), load_lb=0).rain == expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [(0.4, L), (0.5, M), (0.9, M), (1.0, H), (1.9, H), (2.0, S), (3.0, S), (3.1, NT)],
)
def test_snow_bands(rate, expected):
    assert assess(calm(snow_in_hr=rate), load_lb=0).snow == expected


@pytest.mark.parametrize("load", [0, 30_000, 45_000, 80_000])
def test_wind_at_or_above_55_is_no_travel_for_any_load(load):
    assert assess(calm(wind_mph=55), load_lb=load).level == NT


@pytest.mark.parametrize(
    ("mph", "load", "expected"),
    [
        (45, 30_000, S),
        (45, 30_001, NT),
        (54, 50_000, NT),
        (35, 40_000, H),
        (35, 40_001, S),
        (44, 60_000, S),
        (30, 80_000, M),
    ],
)
def test_load_escalates_wind_risk(mph, load, expected):
    assert assess(calm(wind_mph=mph), load_lb=load).level == expected


def test_checkpoint_takes_worst_factor():
    result = assess(calm(wind_mph=26, rain_in_hr=0.3, snow_in_hr=0.1), load_lb=20_000)

    assert result.level == H
    assert result.drivers == ["rain"]


def test_calm_weather_has_no_drivers():
    assert assess(calm(), load_lb=40_000).drivers == []


@pytest.mark.parametrize(
    ("mph", "expected"),
    [(0, 0.0), (12.5, 0.5), (25, 1.0), (30, 1.5), (45, 3.0), (55, 4.0), (90, 4.0)],
)
def test_score_is_continuous_across_wind_bands(mph, expected):
    assert score(calm(wind_mph=mph), load_lb=0) == pytest.approx(expected)


def test_score_floor_matches_discrete_level():
    for mph in range(0, 70, 3):
        conditions = calm(wind_mph=mph, rain_in_hr=0.2)
        assert int(score(conditions, 35_000)) == assess(conditions, 35_000).level


@pytest.mark.parametrize(("rain", "snow"), [(1.0, 0), (0, 3.0), (1.01, 0), (0.25, 2.0)])
def test_score_agrees_with_level_on_band_edges(rain, snow):
    conditions = calm(rain_in_hr=rain, snow_in_hr=snow)

    assert int(score(conditions, 0)) == assess(conditions, 0).level


def test_score_carries_load_escalation():
    assert score(calm(wind_mph=40), load_lb=45_000) == pytest.approx(3.5)
    assert score(calm(wind_mph=50), load_lb=31_000) == 4.0

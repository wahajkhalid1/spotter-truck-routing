from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self):
        return self.name.replace("_", " ").title()


WIND_MPH = (25, 35, 45, 55)
RAIN_IN_PER_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_IN_PER_HR = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_LB = 30_000
VERY_HEAVY_LOAD_LB = 40_000


@dataclass(frozen=True)
class Conditions:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Assessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel

    @property
    def drivers(self):
        factors = {"wind": self.wind, "rain": self.rain, "snow": self.snow}
        if self.level == RiskLevel.LOW:
            return []
        return [name for name, level in factors.items() if level == self.level]


def wind_level(mph):
    level = RiskLevel.LOW
    for step, threshold in enumerate(WIND_MPH, start=1):
        if mph >= threshold:
            level = RiskLevel(step)
    return level


def precipitation_level(rate, thresholds):
    moderate, high, severe, no_travel = thresholds
    if rate > no_travel:
        return RiskLevel.NO_TRAVEL
    if rate >= severe:
        return RiskLevel.SEVERE
    if rate >= high:
        return RiskLevel.HIGH
    if rate >= moderate:
        return RiskLevel.MODERATE
    return RiskLevel.LOW


def apply_load(wind, load_lb):
    if wind == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_LB:
        return RiskLevel.NO_TRAVEL
    if wind == RiskLevel.HIGH and load_lb > VERY_HEAVY_LOAD_LB:
        return RiskLevel.SEVERE
    return wind


def assess(conditions, load_lb):
    wind = apply_load(wind_level(conditions.wind_mph), load_lb)
    rain = precipitation_level(conditions.rain_in_hr, RAIN_IN_PER_HR)
    snow = precipitation_level(conditions.snow_in_hr, SNOW_IN_PER_HR)
    return Assessment(level=max(wind, rain, snow), wind=wind, rain=rain, snow=snow)


def band_position(value, thresholds):
    edges = (0.0, *thresholds)
    for level, (low, high) in enumerate(zip(edges, edges[1:], strict=False)):
        if value < high:
            return level + (value - low) / (high - low)
    return float(RiskLevel.NO_TRAVEL)


def within_level(position, level):
    if level == RiskLevel.NO_TRAVEL:
        return float(level)
    return min(max(position, float(level)), level + 0.99)


def score(conditions, load_lb):
    raw_wind = wind_level(conditions.wind_mph)
    wind_lvl = apply_load(raw_wind, load_lb)
    wind = band_position(conditions.wind_mph, WIND_MPH) + (wind_lvl - raw_wind)
    rain = band_position(conditions.rain_in_hr, RAIN_IN_PER_HR)
    snow = band_position(conditions.snow_in_hr, SNOW_IN_PER_HR)
    return max(
        within_level(wind, wind_lvl),
        within_level(rain, precipitation_level(conditions.rain_in_hr, RAIN_IN_PER_HR)),
        within_level(snow, precipitation_level(conditions.snow_in_hr, SNOW_IN_PER_HR)),
    )

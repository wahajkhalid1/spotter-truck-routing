import math
from dataclasses import dataclass
from datetime import timedelta

EARTH_RADIUS_MI = 3958.8
MIN_FINAL_LEG = 0.25


@dataclass(frozen=True)
class TrackPoint:
    lat: float
    lng: float
    mile: float
    seconds: float


@dataclass(frozen=True)
class Checkpoint:
    lat: float
    lng: float
    mile: float
    seconds: float

    def eta(self, departure):
        return departure + timedelta(seconds=self.seconds)


def haversine_mi(lat1, lng1, lat2, lng2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MI * math.asin(math.sqrt(a))


def build_track(coords, total_seconds):
    if len(coords) < 2:
        raise ValueError("a route needs at least two points")

    miles = [0.0]
    for (lat1, lng1), (lat2, lng2) in zip(coords, coords[1:], strict=False):
        miles.append(miles[-1] + haversine_mi(lat1, lng1, lat2, lng2))

    total = miles[-1] or 1.0
    return [
        TrackPoint(lat, lng, mile, total_seconds * mile / total)
        for (lat, lng), mile in zip(coords, miles, strict=True)
    ]


def track_from_spans(coords, spans, total_seconds=None):
    if len(coords) < 2:
        raise ValueError("a route needs at least two points")

    seconds = [0.0] * len(coords)
    miles = [0.0]
    for (lat1, lng1), (lat2, lng2) in zip(coords, coords[1:], strict=False):
        miles.append(miles[-1] + haversine_mi(lat1, lng1, lat2, lng2))

    span_total = sum(duration for _, duration in spans)
    scale = total_seconds / span_total if total_seconds and span_total else 1.0
    elapsed = 0.0
    bounds = [span[0] for span in spans] + [len(coords) - 1]
    for (start, raw_duration), end in zip(spans, bounds[1:], strict=True):
        duration = raw_duration * scale
        span_miles = miles[end] - miles[start]
        for i in range(start + 1, end + 1):
            share = (miles[i] - miles[start]) / span_miles if span_miles else 1.0
            seconds[i] = elapsed + duration * share
        elapsed += duration

    return [
        TrackPoint(lat, lng, mile, sec)
        for (lat, lng), mile, sec in zip(coords, miles, seconds, strict=True)
    ]


def point_at_mile(track, mile):
    if mile <= 0:
        first = track[0]
        return Checkpoint(first.lat, first.lng, 0.0, first.seconds)

    for a, b in zip(track, track[1:], strict=False):
        if b.mile >= mile:
            span = b.mile - a.mile
            t = (mile - a.mile) / span if span else 0.0
            return Checkpoint(
                lat=a.lat + (b.lat - a.lat) * t,
                lng=a.lng + (b.lng - a.lng) * t,
                mile=mile,
                seconds=a.seconds + (b.seconds - a.seconds) * t,
            )

    last = track[-1]
    return Checkpoint(last.lat, last.lng, last.mile, last.seconds)


def sample_checkpoints(track, interval_mi):
    if interval_mi <= 0:
        raise ValueError("interval must be positive")

    total = track[-1].mile
    marks = [i * interval_mi for i in range(int(total // interval_mi) + 1)]
    if len(marks) > 1 and total - marks[-1] < interval_mi * MIN_FINAL_LEG:
        marks[-1] = total
    elif total > marks[-1]:
        marks.append(total)
    return [point_at_mile(track, mark) for mark in marks]

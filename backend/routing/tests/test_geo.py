from datetime import UTC, datetime

import pytest

from routing.geo import (
    build_track,
    haversine_mi,
    point_at_mile,
    sample_checkpoints,
    track_from_spans,
)


def straight_line(miles, steps=20):
    lat_per_mile = 1 / 69.05
    return [(i * miles / steps * lat_per_mile, -100.0) for i in range(steps + 1)]


def test_haversine_one_degree_of_latitude():
    assert haversine_mi(0, 0, 1, 0) == pytest.approx(69.09, abs=0.05)


def test_track_spreads_time_by_distance():
    track = build_track(straight_line(100), total_seconds=7200)

    assert track[-1].mile == pytest.approx(100, rel=1e-3)
    assert track[10].seconds == pytest.approx(3600, rel=1e-3)


def test_spans_give_slower_sections_more_time():
    coords = straight_line(100, steps=4)
    track = track_from_spans(coords, [(0, 600), (2, 3000)])

    assert track[2].seconds == pytest.approx(600)
    assert track[3].seconds == pytest.approx(2100, rel=1e-3)
    assert track[4].seconds == pytest.approx(3600)


def test_span_times_are_scaled_to_the_route_total():
    coords = straight_line(100, steps=4)
    track = track_from_spans(coords, [(0, 600), (2, 3000)], total_seconds=3960)

    assert track[2].seconds == pytest.approx(660)
    assert track[-1].seconds == pytest.approx(3960)


def test_point_at_mile_interpolates_position_and_time():
    track = build_track(straight_line(100), total_seconds=6000)

    point = point_at_mile(track, 37.5)

    assert point.mile == 37.5
    assert point.seconds == pytest.approx(2250, rel=1e-3)
    assert haversine_mi(track[0].lat, track[0].lng, point.lat, point.lng) == pytest.approx(
        37.5, rel=1e-3
    )


@pytest.mark.parametrize(("interval", "count"), [(10, 12), (25, 6), (50, 3)])
def test_sampling_includes_start_and_destination(interval, count):
    track = build_track(straight_line(110), total_seconds=7200)

    checkpoints = sample_checkpoints(track, interval)

    assert len(checkpoints) == count
    assert checkpoints[0].mile == 0
    assert checkpoints[-1].mile == pytest.approx(track[-1].mile)


def test_short_final_leg_merges_into_destination():
    track = build_track(straight_line(103), total_seconds=3600)

    miles = [cp.mile for cp in sample_checkpoints(track, 25)]

    assert miles[:-1] == [0, 25, 50, 75]
    assert miles[-1] == pytest.approx(track[-1].mile)


def test_long_final_leg_gets_its_own_checkpoint():
    track = build_track(straight_line(115), total_seconds=3600)

    miles = [cp.mile for cp in sample_checkpoints(track, 25)]

    assert miles[:-1] == [0, 25, 50, 75, 100]


def test_route_shorter_than_interval_has_both_ends():
    track = build_track(straight_line(4), total_seconds=600)

    assert len(sample_checkpoints(track, 10)) == 2


def test_no_duplicate_destination_when_distance_is_a_multiple():
    track = build_track(straight_line(100), total_seconds=3600)
    total = track[-1].mile

    miles = [cp.mile for cp in sample_checkpoints(track, total / 4)]

    assert len(miles) == 5


def test_checkpoint_eta_adds_travel_time_to_departure():
    track = build_track(straight_line(50), total_seconds=3600)
    departure = datetime(2026, 12, 9, 8, 0, tzinfo=UTC)

    last = sample_checkpoints(track, 25)[-1]

    assert last.eta(departure) == datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


def test_short_route_is_rejected():
    with pytest.raises(ValueError):
        build_track([(0, 0)], 10)

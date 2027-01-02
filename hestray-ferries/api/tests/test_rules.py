from __future__ import annotations

from datetime import date, datetime

import pytest

from hestray_api import ship, timetable


@pytest.mark.parametrize(
    ("legs", "people", "length", "pence"),
    [
        (1, 1, None, 420),
        (2, 3, None, 2070),
        (1, 1, 225, 1020),
        (1, 1, 500, 1900),
        (1, 1, 501, 2210),
        (1, 1, 600, 2210),
        (1, 1, 601, 2520),
        (2, 2, 450, 1380 + 2368),
    ],
)
def test_fares(legs, people, length, pence):
    assert ship.fare_pence(legs, people, length) == pence


@pytest.mark.parametrize(
    ("direction", "origin", "destination", "expected"),
    [
        ("out", "KIL", "HSK", (0, 2)),
        ("out", "HES", "HSK", (1, 2)),
        ("out", "HSK", "KIL", None),
        ("back", "HSK", "HES", (0, 1)),
        ("back", "HES", "HES", None),
        ("out", "KIL", "XXX", None),
    ],
)
def test_stops(direction, origin, destination, expected):
    assert ship.stops(direction, origin, destination) == expected


def test_the_ship_is_always_where_it_needs_to_be():
    """One ship: each sailing must start where the last one ended, after it arrived."""
    for day in (date(2027, 5, 12), date(2027, 5, 16)):
        arrived, here = None, "KIL"
        for s in timetable.sailings_on(day):
            leaves = timetable.call_time(day, s.departs, s.direction, 0, False)
            assert ship.route(s.direction)[0] == here
            assert arrived is None or arrived <= leaves
            arrived = timetable.call_time(day, s.departs, s.direction, 2, True)
            here = ship.route(s.direction)[-1]
        assert here == "KIL"


def test_call_times_include_the_turnround():
    def at(stop, arriving):
        return timetable.call_time(date(2027, 5, 13), "07:15", "out", stop, arriving)

    assert at(0, False) == datetime(2027, 5, 13, 7, 15)
    assert at(1, True) == datetime(2027, 5, 13, 7, 55)
    assert at(1, False) == datetime(2027, 5, 13, 8, 5)
    assert at(2, True) == datetime(2027, 5, 13, 8, 40)

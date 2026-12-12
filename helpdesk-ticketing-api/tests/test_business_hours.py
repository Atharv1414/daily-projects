import random
from datetime import date, datetime, time, timedelta

import pytest
from conftest import LONDON, london

from helpdesk_api.business_hours import UTC, AlwaysOpenCalendar, BusinessCalendar

CAL = BusinessCalendar()


def test_minutes_within_one_day():
    assert CAL.minutes_between(london(2026, 12, 7, 10, 0), london(2026, 12, 7, 12, 30)) == 150


def test_time_outside_opening_hours_does_not_count():
    # 08:00 to 19:00 on a Monday is only the 09:00-17:30 window.
    assert CAL.minutes_between(london(2026, 12, 7, 8, 0), london(2026, 12, 7, 19, 0)) == 510


def test_weekend_is_skipped():
    friday_4pm, monday_10am = london(2026, 12, 11, 16, 0), london(2026, 12, 14, 10, 0)
    assert CAL.minutes_between(friday_4pm, monday_10am) == 90 + 60
    assert CAL.add_minutes(friday_4pm, 150) == monday_10am.astimezone(UTC)


def test_christmas_bank_holidays_are_skipped():
    # Thu 24 Dec 17:00 + 60 minutes: Fri 25 and Mon 28 (Boxing Day substitute) are holidays.
    due = CAL.add_minutes(london(2026, 12, 24, 17, 0), 60)
    assert due.astimezone(LONDON) == london(2026, 12, 29, 9, 30)


def test_easter_and_clock_change_2027():
    # Good Friday 26 Mar, clocks go forward Sun 28 Mar, Easter Monday 29 Mar.
    due = CAL.add_minutes(london(2027, 3, 25, 17, 0), 60)
    assert due.astimezone(LONDON) == london(2027, 3, 30, 9, 30)
    assert due.utcoffset() == timedelta(0) and due.hour == 8  # 09:30 BST is 08:30 UTC


def test_start_before_opening_rolls_to_opening_time():
    assert CAL.add_minutes(london(2026, 12, 7, 6, 0), 0) == london(2026, 12, 7, 9, 0).astimezone(UTC)
    assert CAL.next_opening(london(2026, 12, 12, 11, 0)) == london(2026, 12, 14, 9, 0).astimezone(UTC)


def test_is_open():
    assert CAL.is_open(london(2026, 12, 7, 9, 0))
    assert not CAL.is_open(london(2026, 12, 7, 17, 30))
    assert not CAL.is_open(london(2026, 12, 25, 12, 0))


def test_add_then_measure_round_trips():
    rng = random.Random(42)
    for _ in range(300):
        start = london(2026, 1, 1, 0, 0) + timedelta(minutes=rng.randint(0, 700 * 24 * 60))
        minutes = rng.randint(0, 5000)
        assert CAL.minutes_between(start, CAL.add_minutes(start, minutes)) == pytest.approx(minutes)


def test_reversed_interval_is_zero_and_naive_is_rejected():
    assert CAL.minutes_between(london(2026, 12, 8, 10, 0), london(2026, 12, 7, 10, 0)) == 0
    with pytest.raises(ValueError):
        CAL.minutes_between(datetime(2026, 12, 7, 10), london(2026, 12, 7, 11, 0))
    with pytest.raises(ValueError):
        CAL.add_minutes(london(2026, 12, 7, 10, 0), -1)


def test_invalid_calendar_settings():
    with pytest.raises(ValueError):
        BusinessCalendar(opens=time(17), closes=time(9))
    closed_forever = BusinessCalendar(working_weekdays=frozenset())
    with pytest.raises(ValueError):
        closed_forever.add_minutes(london(2026, 12, 7, 10, 0), 1)


def test_always_open_calendar_counts_every_minute():
    cal = AlwaysOpenCalendar()
    start = london(2026, 12, 25, 23, 0)
    assert cal.add_minutes(start, 120) == london(2026, 12, 26, 1, 0).astimezone(UTC)
    assert cal.minutes_between(start, london(2026, 12, 26, 1, 0)) == 120
    assert cal.minutes_between(london(2026, 12, 26, 1, 0), start) == 0
    with pytest.raises(ValueError):
        cal.add_minutes(start, -5)


def test_working_day_rules():
    assert CAL.is_working_day(date(2026, 12, 24))
    assert not CAL.is_working_day(date(2026, 12, 28))
    assert CAL.window(date(2026, 12, 26)) is None
    assert CAL.minutes_per_day == 510

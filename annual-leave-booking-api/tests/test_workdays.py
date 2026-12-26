from datetime import date

import pytest

from leave_booking.errors import DomainError
from leave_booking.workdays import (
    bank_holidays,
    bank_holidays_on_pattern,
    format_pattern,
    is_bank_holiday,
    leave_days,
    parse_pattern,
    working_days,
)

FULL = parse_pattern("MON,TUE,WED,THU,FRI")


def test_substitute_days_when_holidays_fall_at_the_weekend():
    assert is_bank_holiday(date(2026, 12, 28))  # Boxing Day 2026 is a Saturday
    assert is_bank_holiday(date(2027, 12, 27)) and is_bank_holiday(date(2027, 12, 28))
    assert not is_bank_holiday(date(2027, 12, 25))
    assert all(len(bank_holidays(y)) == 8 for y in (2025, 2026, 2027, 2028))


def test_unloaded_year_is_refused():
    with pytest.raises(DomainError) as exc:
        bank_holidays(2031)
    assert exc.value.code == "unsupported_year"


@pytest.mark.parametrize(
    "text, message",
    [("", "at least one"), ("MON,FUNDAY", "FUNDAY"), ("MON,mon", "twice")],
)
def test_pattern_validation(text, message):
    with pytest.raises(DomainError, match=message):
        parse_pattern(text)


def test_pattern_round_trip_is_normalised():
    assert format_pattern(parse_pattern(" fri, mon ,wed")) == "MON,WED,FRI"


def test_easter_week_skips_bank_holidays():
    # Easter Monday 29 March 2027 is not leave; Tuesday to Friday is four days.
    assert leave_days(date(2027, 3, 29), date(2027, 4, 2), FULL, False, False) == 4
    assert len(working_days(date(2027, 3, 22), date(2027, 4, 2), FULL)) == 8


def test_part_time_pattern_only_counts_working_days():
    pattern = parse_pattern("MON,TUE,WED")
    assert leave_days(date(2027, 6, 7), date(2027, 6, 13), pattern, False, False) == 3
    assert bank_holidays_on_pattern(date(2027, 1, 1), date(2027, 12, 31), pattern) == 6


@pytest.mark.parametrize(
    "start, end, start_half, end_half, expected",
    [
        ((2027, 6, 7), (2027, 6, 8), True, True, 1.0),
        ((2027, 6, 7), (2027, 6, 7), True, False, 0.5),
        ((2027, 6, 7), (2027, 6, 7), False, True, 0.5),
        ((2027, 6, 4), (2027, 6, 11), False, True, 5.5),
    ],
)
def test_half_days(start, end, start_half, end_half, expected):
    assert leave_days(date(*start), date(*end), FULL, start_half, end_half) == expected


@pytest.mark.parametrize(
    "start, end, kwargs, code",
    [
        ((2027, 6, 8), (2027, 6, 7), {}, "invalid_dates"),
        ((2027, 12, 30), (2028, 1, 4), {}, "spans_leave_years"),
        ((2027, 6, 5), (2027, 6, 6), {}, "no_working_days"),
        ((2027, 6, 5), (2027, 6, 7), {"start_half": True}, "half_day_not_working"),
        ((2027, 6, 7), (2027, 6, 7), {"start_half": True, "end_half": True}, "invalid_half_days"),
    ],
)
def test_invalid_requests(start, end, kwargs, code):
    args = {"start_half": False, "end_half": False, **kwargs}
    with pytest.raises(DomainError) as exc:
        leave_days(date(*start), date(*end), FULL, **args)
    assert exc.value.code == code

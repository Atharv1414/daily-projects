from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from loyalty_data_erasure.deadlines import BANK_HOLIDAYS, due_date


@pytest.mark.parametrize(
    ("received", "due"),
    [
        ("2026-01-19", "2026-02-19"),
        ("2026-01-31", "2026-03-02"),  # 28 February is a Saturday
        ("2026-11-25", "2026-12-29"),  # Christmas, Boxing Day, weekend, substitute day
        ("2026-12-01", "2027-01-04"),  # New Year's Day, then a weekend
    ],
)
def test_one_calendar_month_then_the_next_working_day(received, due):
    assert due_date(date.fromisoformat(received)) == date.fromisoformat(due)


def test_a_complex_request_has_three_months():
    assert due_date(date(2026, 1, 19), extended=True) == date(2026, 4, 20)


@given(st.dates(date(2026, 1, 1), date(2027, 11, 1)))
def test_due_dates_are_working_days_and_never_early(received):
    due = due_date(received)
    assert due.weekday() < 5
    assert due not in BANK_HOLIDAYS
    assert 28 <= (due - received).days <= 36

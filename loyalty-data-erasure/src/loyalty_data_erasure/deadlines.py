"""When an answer is due: one calendar month, counted the way the ICO describes it."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

BANK_HOLIDAYS = frozenset(
    date.fromisoformat(d)
    for d in [
        "2025-12-25",
        "2025-12-26",
        "2026-01-01",
        "2026-04-03",
        "2026-04-06",
        "2026-05-04",
        "2026-05-25",
        "2026-08-31",
        "2026-12-25",
        "2026-12-28",
        "2027-01-01",
        "2027-03-26",
        "2027-03-29",
        "2027-05-03",
        "2027-05-31",
        "2027-08-30",
        "2027-12-27",
        "2027-12-28",
    ]
)
"""England and Wales. A date outside these years is only checked for weekends."""


def add_months(day: date, months: int) -> date:
    """The same day of a later month, or its last day if there is no such day."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def due_date(received_on: date, extended: bool = False) -> date:
    """One month, or three for a complex request. A due date that is not a working day moves on."""
    due = add_months(received_on, 3 if extended else 1)
    while due.weekday() >= 5 or due in BANK_HOLIDAYS:
        due += timedelta(days=1)
    return due

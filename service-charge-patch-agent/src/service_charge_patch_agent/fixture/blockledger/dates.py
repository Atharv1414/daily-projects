"""Calendar helpers: quarter days and month arithmetic."""

import calendar
from datetime import date

# Half-yearly demands fall on Lady Day and Michaelmas.
QUARTER_DAYS = [(3, 25), (9, 29)]


def add_months(day: date, months: int) -> date:
    """Same day-of-month `months` later, clamped to the month's last day (31 Aug + 6 = 28/29 Feb)."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day.day, last_day))


def next_demand_date(after: date) -> date:
    """The first half-year quarter day strictly after `after`."""
    for year in (after.year, after.year + 1):
        for month, dom in QUARTER_DAYS:
            candidate = date(year, month, dom)
            if candidate > after:
                return candidate
    raise AssertionError("unreachable")

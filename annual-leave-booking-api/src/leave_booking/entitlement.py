"""Allowance rules: statutory minimum, pro-rata, carry-over and holiday pay.

Pure functions with no database access, so every rule is easy to test on its own.

Policy modelled (common in UK employers):
* Full-time staff get ``contractual_days`` plus the year's bank holidays (25 + 8 = 33).
* Part-time staff get the same pro-rated by days worked per week, and the bank holidays that
  land on their working days are taken out of their allowance automatically. This is fairer
  than "bank holidays on top", which over-rewards people who work Mondays.
* People who join or leave in the year get a share by calendar days employed.
* Allowances round up to the nearest half day, never down.
"""

from __future__ import annotations

import math
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from .errors import DomainError

STATUTORY_WEEKS = 5.6
STATUTORY_CAP_DAYS = 28.0
DEFAULT_CARRY_OVER_CAP = 5.0


def round_up_half(value: float) -> float:
    """Round up to the nearest 0.5 day, tolerating float noise (26.0000001 stays 26.0)."""
    return math.ceil(round(value * 2, 6)) / 2


def statutory_minimum(days_per_week: int) -> float:
    """Working Time Regulations: 5.6 weeks, capped at 28 days."""
    return min(STATUTORY_WEEKS * days_per_week, STATUTORY_CAP_DAYS)


def full_year_allowance(contractual_days: float, bank_holiday_count: int, days_per_week: int) -> float:
    """Allowance including bank holidays for someone employed all year."""
    if not 1 <= days_per_week <= 7:
        raise DomainError("invalid_pattern", "Days per week must be between 1 and 7.")
    return round_up_half((contractual_days + bank_holiday_count) * min(days_per_week, 5) / 5)


def check_statutory(contractual_days: float, bank_holiday_count: int, days_per_week: int) -> None:
    allowance = full_year_allowance(contractual_days, bank_holiday_count, days_per_week)
    minimum = statutory_minimum(days_per_week)
    if allowance < minimum:
        raise DomainError(
            "below_statutory_minimum",
            f"An allowance of {allowance} days is below the statutory minimum of {minimum} days.",
            allowance=allowance,
            statutory_minimum=minimum,
        )


def service_fraction(year: int, employed_from: date, employed_to: date | None) -> float:
    """Share of the leave year (by calendar days) the person is employed."""
    year_start, year_end = date(year, 1, 1), date(year, 12, 31)
    first = max(year_start, employed_from)
    last = min(year_end, employed_to) if employed_to else year_end
    if last < first:
        return 0.0
    return ((last - first).days + 1) / ((year_end - year_start).days + 1)


def pro_rata_allowance(full_year: float, fraction: float) -> float:
    return round_up_half(full_year * fraction)


def carry_forward(unused: float, cap: float = DEFAULT_CARRY_OVER_CAP) -> float:
    """Days moved into next year: unused days, capped, never negative."""
    return max(0.0, min(unused, cap))


def daily_rate(annual_salary: Decimal, days_per_week: int) -> Decimal:
    """Pay for one day of leave: salary over the working days in 52 weeks."""
    return annual_salary / Decimal(52 * days_per_week)


def to_pence(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

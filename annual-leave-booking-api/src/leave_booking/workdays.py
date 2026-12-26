"""Working-day arithmetic: bank holidays, working patterns and leave days.

The leave year runs 1 January to 31 December. Bank holidays are those for England and Wales,
including substitute days when a holiday falls at a weekend (for example 28 December 2026,
because Boxing Day is a Saturday).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import date, timedelta

from .errors import DomainError

BANK_HOLIDAYS: dict[int, tuple[tuple[date, str], ...]] = {
    2025: (
        (date(2025, 1, 1), "New Year's Day"),
        (date(2025, 4, 18), "Good Friday"),
        (date(2025, 4, 21), "Easter Monday"),
        (date(2025, 5, 5), "Early May bank holiday"),
        (date(2025, 5, 26), "Spring bank holiday"),
        (date(2025, 8, 25), "Summer bank holiday"),
        (date(2025, 12, 25), "Christmas Day"),
        (date(2025, 12, 26), "Boxing Day"),
    ),
    2026: (
        (date(2026, 1, 1), "New Year's Day"),
        (date(2026, 4, 3), "Good Friday"),
        (date(2026, 4, 6), "Easter Monday"),
        (date(2026, 5, 4), "Early May bank holiday"),
        (date(2026, 5, 25), "Spring bank holiday"),
        (date(2026, 8, 31), "Summer bank holiday"),
        (date(2026, 12, 25), "Christmas Day"),
        (date(2026, 12, 28), "Boxing Day (substitute day)"),
    ),
    2027: (
        (date(2027, 1, 1), "New Year's Day"),
        (date(2027, 3, 26), "Good Friday"),
        (date(2027, 3, 29), "Easter Monday"),
        (date(2027, 5, 3), "Early May bank holiday"),
        (date(2027, 5, 31), "Spring bank holiday"),
        (date(2027, 8, 30), "Summer bank holiday"),
        (date(2027, 12, 27), "Christmas Day (substitute day)"),
        (date(2027, 12, 28), "Boxing Day (substitute day)"),
    ),
    2028: (
        (date(2028, 1, 3), "New Year's Day (substitute day)"),
        (date(2028, 4, 14), "Good Friday"),
        (date(2028, 4, 17), "Easter Monday"),
        (date(2028, 5, 1), "Early May bank holiday"),
        (date(2028, 5, 29), "Spring bank holiday"),
        (date(2028, 8, 28), "Summer bank holiday"),
        (date(2028, 12, 25), "Christmas Day"),
        (date(2028, 12, 26), "Boxing Day"),
    ),
}

WEEKDAY_NAMES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def supported_years() -> list[int]:
    return sorted(BANK_HOLIDAYS)


def bank_holidays(year: int) -> tuple[tuple[date, str], ...]:
    """Bank holidays in ``year``; refuses years whose dates are not loaded yet."""
    try:
        return BANK_HOLIDAYS[year]
    except KeyError:
        raise DomainError(
            "unsupported_year",
            f"Bank holidays for {year} are not loaded. Supported years: {supported_years()}.",
        ) from None


def is_bank_holiday(day: date) -> bool:
    return any(d == day for d, _ in bank_holidays(day.year))


def parse_pattern(text: str) -> frozenset[int]:
    """Parse a working pattern such as ``"MON,TUE,THU"`` into weekday numbers (Monday = 0)."""
    names = [part.strip().upper() for part in text.split(",") if part.strip()]
    if not names:
        raise DomainError("invalid_pattern", "A working pattern needs at least one day.")
    unknown = [n for n in names if n not in WEEKDAY_NAMES]
    if unknown:
        raise DomainError("invalid_pattern", f"Unknown weekday(s): {', '.join(unknown)}.")
    if len(set(names)) != len(names):
        raise DomainError("invalid_pattern", "A working pattern lists a day twice.")
    return frozenset(WEEKDAY_NAMES.index(n) for n in names)


def format_pattern(days: Iterable[int]) -> str:
    return ",".join(WEEKDAY_NAMES[d] for d in sorted(days))


def dates_between(start: date, end: date) -> Iterator[date]:
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def working_days(start: date, end: date, pattern: frozenset[int]) -> list[date]:
    """Days in ``[start, end]`` that the person normally works and that are not bank holidays."""
    return [d for d in dates_between(start, end) if d.weekday() in pattern and not is_bank_holiday(d)]


def bank_holidays_on_pattern(start: date, end: date, pattern: frozenset[int]) -> int:
    """Bank holidays in ``[start, end]`` that land on one of the person's working days."""
    count = 0
    for year in range(start.year, end.year + 1):
        count += sum(1 for d, _ in bank_holidays(year) if start <= d <= end and d.weekday() in pattern)
    return count


def leave_days(start: date, end: date, pattern: frozenset[int], start_half: bool, end_half: bool) -> float:
    """Days of allowance a request uses.

    ``start_half`` means the first day is afternoon only; ``end_half`` means the last day is
    morning only. A single-day request with either flag is half a day. Half-day flags must sit
    on a working day, and a request must use at least half a day.
    """
    if end < start:
        raise DomainError("invalid_dates", "The end date is before the start date.")
    if start.year != end.year:
        raise DomainError(
            "spans_leave_years",
            "A request cannot cross 31 December. Book each leave year separately.",
        )
    days = working_days(start, end, pattern)
    if not days:
        raise DomainError("no_working_days", "There are no working days in this request.")
    if (start_half and start not in days) or (end_half and end not in days):
        raise DomainError("half_day_not_working", "A half day must fall on a working day.")
    if start == end:
        if start_half and end_half:
            raise DomainError("invalid_half_days", "A single day cannot be both afternoon and morning only.")
        return 0.5 if (start_half or end_half) else 1.0
    return len(days) - 0.5 * start_half - 0.5 * end_half

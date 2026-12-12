"""Working-time calendars used to measure SLA clocks.

An SLA of "4 business hours" means four hours of the service desk's working day, so a ticket raised at
16:30 on a Friday is due at 11:30 on Monday, and a ticket raised on Christmas Eve skips the bank holidays.
Two calendars share one interface:

* :class:`BusinessCalendar` counts only time inside opening hours on working days, in a local time zone
  (so the British Summer Time change is handled by ``zoneinfo``, not by hand).
* :class:`AlwaysOpenCalendar` counts every minute, for P1 incidents that are worked around the clock.

All inputs and outputs are timezone-aware datetimes; results are returned in UTC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Protocol
from zoneinfo import ZoneInfo

UTC = timezone.utc

#: England and Wales bank holidays (gov.uk), including substitute days when a holiday falls at a weekend.
ENGLAND_BANK_HOLIDAYS: frozenset[date] = frozenset(
    {
        # 2026
        date(2026, 1, 1),
        date(2026, 4, 3),
        date(2026, 4, 6),
        date(2026, 5, 4),
        date(2026, 5, 25),
        date(2026, 8, 31),
        date(2026, 12, 25),
        date(2026, 12, 28),
        # 2027
        date(2027, 1, 1),
        date(2027, 3, 26),
        date(2027, 3, 29),
        date(2027, 5, 3),
        date(2027, 5, 31),
        date(2027, 8, 30),
        date(2027, 12, 27),
        date(2027, 12, 28),
    }
)

_MAX_DAYS_SCANNED = 3660


def _require_aware(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")


class Calendar(Protocol):
    """Anything that can measure and add working minutes."""

    name: str

    def minutes_between(self, start: datetime, end: datetime) -> float:
        """Working minutes in the interval ``[start, end)``; zero if ``end <= start``."""
        ...

    def add_minutes(self, start: datetime, minutes: float) -> datetime:
        """The instant at which ``minutes`` working minutes have elapsed after ``start``."""
        ...


@dataclass(frozen=True)
class AlwaysOpenCalendar:
    """A 24x7 calendar: every minute counts."""

    name: str = "24x7"

    def minutes_between(self, start: datetime, end: datetime) -> float:
        _require_aware(start, "start")
        _require_aware(end, "end")
        return max(0.0, (end - start).total_seconds() / 60)

    def add_minutes(self, start: datetime, minutes: float) -> datetime:
        _require_aware(start, "start")
        if minutes < 0:
            raise ValueError("minutes must be non-negative")
        return (start + timedelta(minutes=minutes)).astimezone(UTC)


@dataclass(frozen=True)
class BusinessCalendar:
    """Opening hours on working days in one time zone, minus public holidays."""

    timezone: str = "Europe/London"
    opens: time = time(9, 0)
    closes: time = time(17, 30)
    working_weekdays: frozenset[int] = frozenset({0, 1, 2, 3, 4})
    holidays: frozenset[date] = field(default=ENGLAND_BANK_HOLIDAYS)
    name: str = "business"

    def __post_init__(self) -> None:
        if self.closes <= self.opens:
            raise ValueError("closing time must be after opening time")

    @property
    def minutes_per_day(self) -> int:
        """Length of one working day in minutes (510 for 09:00 to 17:30)."""
        return (self.closes.hour * 60 + self.closes.minute) - (self.opens.hour * 60 + self.opens.minute)

    def is_working_day(self, day: date) -> bool:
        return day.weekday() in self.working_weekdays and day not in self.holidays

    def window(self, day: date) -> tuple[datetime, datetime] | None:
        """The day's opening window in UTC, or ``None`` on a weekend or holiday."""
        if not self.is_working_day(day):
            return None
        zone = ZoneInfo(self.timezone)
        start = datetime.combine(day, self.opens, tzinfo=zone).astimezone(UTC)
        end = datetime.combine(day, self.closes, tzinfo=zone).astimezone(UTC)
        return start, end

    def _local_date(self, value: datetime) -> date:
        return value.astimezone(ZoneInfo(self.timezone)).date()

    def is_open(self, at: datetime) -> bool:
        """Whether the desk is staffed at ``at``."""
        _require_aware(at, "at")
        window = self.window(self._local_date(at))
        return window is not None and window[0] <= at < window[1]

    def minutes_between(self, start: datetime, end: datetime) -> float:
        _require_aware(start, "start")
        _require_aware(end, "end")
        if end <= start:
            return 0.0
        total = 0.0
        day = self._local_date(start)
        last = self._local_date(end)
        while day <= last:
            window = self.window(day)
            if window is not None:
                lo, hi = max(start, window[0]), min(end, window[1])
                if hi > lo:
                    total += (hi - lo).total_seconds() / 60
            day += timedelta(days=1)
        return total

    def add_minutes(self, start: datetime, minutes: float) -> datetime:
        _require_aware(start, "start")
        if minutes < 0:
            raise ValueError("minutes must be non-negative")
        remaining = timedelta(minutes=minutes)
        day = self._local_date(start)
        for _ in range(_MAX_DAYS_SCANNED):
            window = self.window(day)
            if window is not None:
                begin = max(start.astimezone(UTC), window[0])
                if begin < window[1]:
                    available = window[1] - begin
                    if remaining <= available:
                        return begin + remaining
                    remaining -= available
            day += timedelta(days=1)
        raise ValueError("no working time found within ten years; check the calendar's settings")

    def next_opening(self, at: datetime) -> datetime:
        """``at`` itself if the desk is open, otherwise the next time it opens."""
        return self.add_minutes(at, 0)

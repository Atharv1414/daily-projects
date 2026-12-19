"""Injectable clock, so tests and the simulation control what "today" is."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timezone

Clock = Callable[[], date]


def utc_today() -> date:
    """Today's date in UTC."""
    return datetime.now(timezone.utc).date()


class FixedClock:
    """A clock that returns a set date until moved."""

    def __init__(self, today: date) -> None:
        self.today = today

    def __call__(self) -> date:
        return self.today

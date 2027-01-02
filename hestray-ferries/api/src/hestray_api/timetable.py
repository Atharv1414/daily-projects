"""The timetable as rules. Sailings become rows in the database when a day is opened for booking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

LEG_MINUTES = (40, 35)  # Kilvarra to Hestray, Hestray to Outer Hesk
TURNROUND = 10
DAYS_OPEN = 60

WEEKDAY = (("out", "07:15"), ("back", "09:30"), ("out", "12:00"), ("back", "14:15"),
           ("out", "16:45"), ("back", "19:00"))  # fmt: skip
SUNDAY = (("out", "10:30"), ("back", "13:00"), ("out", "15:30"), ("back", "18:00"))


@dataclass(frozen=True)
class Planned:
    code: str
    sail_date: date
    departs: str
    direction: str


def sailings_on(day: date) -> list[Planned]:
    rules = SUNDAY if day.weekday() == 6 else WEEKDAY
    return [
        Planned(f"{day:%y%m%d}-{n}", day, departs, direction)
        for n, (direction, departs) in enumerate(rules, start=1)
    ]


def call_time(day: date, departs: str, direction: str, stop: int, arriving: bool) -> datetime:
    """Local time at a stop: when the ship leaves it, or when it arrives there."""
    minutes = LEG_MINUTES if direction == "out" else LEG_MINUTES[::-1]
    at = datetime.combine(day, time.fromisoformat(departs))
    for leg in range(stop):
        at += timedelta(minutes=minutes[leg])
        if leg + 1 < stop or not arriving:
            at += timedelta(minutes=TURNROUND)
    return at

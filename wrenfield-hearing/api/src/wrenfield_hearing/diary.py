"""Which times are free. Pure functions: no database, no clock.

The website has the same rules in JavaScript for its offline demo. Both sides are tested against
contract/contract.json.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from .clinic import CLOSED, ROOMS, STAFF, Service


@dataclass(frozen=True, order=True)
class Claim:
    """One quarter of an hour of one clinician ("s1") or one room ("r1")."""

    resource: str
    day: date
    quarter: int


@dataclass(frozen=True)
class Option:
    start: int
    staff_id: int
    room_id: int


def claims_for(day: date, start: int, quarters: int, staff_id: int, room_id: int) -> list[Claim]:
    """Everything a visit occupies, in the order the primary key keeps it.

    Two bookings that overlap therefore lock rows in the same order, which avoids most deadlocks.
    """
    return sorted(
        Claim(resource, day, q)
        for resource in (f"s{staff_id}", f"r{room_id}")
        for q in range(start, start + quarters)
    )


def options(
    service: Service,
    day: date,
    taken: Iterable[Claim],
    staff_id: int | None = None,
    earliest: int = 0,
) -> list[Option]:
    """Every start that works, with a clinician and a room for it.

    When several clinicians are free, the one with the lighter day comes first.
    """
    if day in CLOSED:
        return []
    used = {(c.resource, c.quarter) for c in taken if c.day == day}
    load = {s.id: sum(1 for r, _ in used if r == f"s{s.id}") for s in STAFF}
    rooms = [r for kind in service.room_kinds for r in ROOMS if r.kind == kind]
    found: list[Option] = []
    for person in sorted(STAFF, key=lambda s: (load[s.id], s.id)):
        hours = person.rota.get(day.weekday())
        if hours is None or service.skill not in person.skills:
            continue
        if staff_id is not None and person.id != staff_id:
            continue
        for start in range(max(hours[0], earliest), hours[1] - service.quarters + 1):
            span = range(start, start + service.quarters)
            if span.start < person.lunch[1] and person.lunch[0] < span.stop:
                continue
            if any((f"s{person.id}", q) in used for q in span):
                continue
            room = next((r for r in rooms if all((f"r{r.id}", q) not in used for q in span)), None)
            if room is not None:
                found.append(Option(start, person.id, room.id))
    return sorted(found, key=lambda o: (o.start, load[o.staff_id], o.staff_id))


def day_summary(choices: list[Option]) -> list[dict]:
    """One entry per start time, naming everyone free then."""
    by_start: dict[int, list[int]] = {}
    for c in choices:
        by_start.setdefault(c.start, []).append(c.staff_id)
    return [{"start": start, "staff": sorted(ids)} for start, ids in sorted(by_start.items())]

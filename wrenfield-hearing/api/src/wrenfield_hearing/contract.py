"""Worked examples of the diary's rules, written to contract/contract.json.

The API tests check the file is up to date. The website's tests run its own copy of the rules
against it, so the two cannot drift apart unnoticed.
"""

from __future__ import annotations

from datetime import date, timedelta

from . import clinic, diary

_MONDAY = date(2027, 1, 11)


def _case(name: str, service: str, day: date, busy: list[tuple], earliest: int = 0) -> dict:
    taken = [c for b in busy for c in diary.claims_for(day, *b)]
    choices = diary.options(clinic.SERVICES[service], day, taken, earliest=earliest)
    return {
        "name": name,
        "service": service,
        "day": day.isoformat(),
        "earliest": earliest,
        "taken": [[c.resource, c.day.isoformat(), c.quarter] for c in taken],
        "times": diary.day_summary(choices),
        "first_choice": (
            {"staff_id": choices[0].staff_id, "room_id": choices[0].room_id} if choices else None
        ),
    }


def build() -> dict:
    tuesday = _MONDAY + timedelta(days=1)
    thursday = _MONDAY + timedelta(days=3)
    return {
        "clinic": clinic.as_dict(),
        "cases": [
            _case("an empty Monday", "check", _MONDAY, []),
            _case("two clinicians, one booth", "check", _MONDAY, [(36, 3, 1, 1), (40, 3, 3, 1)]),
            _case(
                "garden room busy, so fittings use the booth", "fitting", tuesday, [(36, 12, 2, 2)]
            ),
            _case("late clinic on a Thursday", "check", thursday, [], earliest=60),
            _case("the lighter day goes first", "check", tuesday, [(60, 4, 1, 2)]),
            _case("only one person does tinnitus", "tinnitus", tuesday, [(44, 4, 1, 2)]),
            _case("closed on Sunday", "wax", _MONDAY - timedelta(days=1), []),
            _case("closed on a bank holiday", "check", date(2027, 1, 1), []),
            _case("Saturday morning", "wax", _MONDAY + timedelta(days=5), [(40, 2, 3, 3)]),
        ],
    }

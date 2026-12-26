"""Fills the diary with invented visits, through the same code a visitor uses."""

from __future__ import annotations

import random
from datetime import date, timedelta

from .booking import Desk, Person, Slot
from .clinic import SERVICES
from .errors import ClinicError

_FIRST = [
    "Ada",
    "Bilal",
    "Cerys",
    "Dev",
    "Edith",
    "Fergus",
    "Gwen",
    "Hassan",
    "Iris",
    "Jonah",
    "Kezia",
    "Leo",
    "Maud",
    "Nikhil",
    "Orla",
]
_LAST = [
    "Abbott",
    "Begum",
    "Carver",
    "Doyle",
    "Ellery",
    "Finch",
    "Gupta",
    "Holt",
    "Ismail",
    "Jessop",
    "Kaur",
    "Lomax",
]


def seed(desk: Desk, first: date, days: int = 28, busy: float = 0.5, number: int = 3) -> int:
    """Books about `busy` of what can still be offered each day. Returns how many were booked."""
    rng = random.Random(number)
    booked = 0
    for n in range(days):
        day = first + timedelta(days=n)
        for code, share in (("fitting", 0.12), ("tinnitus", 0.12), ("check", 0.42), ("wax", 0.34)):
            times = desk.availability(code, day, 1)[0]["times"]
            wanted = round(len(times) / SERVICES[code].quarters * busy * share * 2)
            for i, choice in enumerate(rng.sample(times, min(wanted, len(times)))):
                follow = None
                if code == "fitting":
                    later = desk.availability("review", day + timedelta(days=14), 14)
                    open_days = [d for d in later if d["times"]]
                    if not open_days:
                        continue
                    target = rng.choice(open_days)
                    follow = Slot(
                        date.fromisoformat(target["day"]), rng.choice(target["times"])["start"]
                    )
                try:
                    held, _ = desk.hold(
                        code, Slot(day, choice["start"]), f"seed-{number}-{day}-{code}-{i}", follow
                    )
                except ClinicError:
                    continue  # two samples overlapped: a real diary is not perfectly packed either
                name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
                email = f"{name.lower().replace(' ', '.')}@example.com"
                desk.confirm(held["ref"], held["code"], Person(name, email, "07700 900123"))
                booked += 1
    return booked

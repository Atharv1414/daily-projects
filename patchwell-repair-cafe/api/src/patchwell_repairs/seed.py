"""Three years of invented repairs and the next few sessions. Seeded, so always the same."""

from __future__ import annotations

import random
from datetime import date, timedelta

from pymongo.database import Database

from .benches import digest
from .catalogue import ITEMS, Item, Part
from .config import DEMO_TICKET_REF, DEMO_TICKET_TOKEN
from .ledger import words
from .notes import NOTES

STARTS = ("10:00", "10:30", "11:00", "11:30", "12:00", "12:30")

# Invented volunteers. Some do one thing, some do several.
REPAIRERS: dict[str, tuple[str, ...]] = {
    "Bettina": ("textiles",),
    "Cal": ("electronics",),
    "Des": ("electrics",),
    "Ifeoma": ("electrics", "electronics"),
    "Jo": ("wood", "textiles"),
    "Sunil": ("electrics", "electronics", "wood"),
    "Walter": ("wood",),
}
TEAMS = (
    ("Bettina", "Des", "Ifeoma", "Jo", "Sunil"),
    ("Cal", "Des", "Jo", "Sunil", "Walter"),
    ("Bettina", "Cal", "Des", "Ifeoma", "Walter"),
)
VISITORS = (
    *("Ada", "Bram", "Carys", "Dev", "Elsie", "Femi", "Greta", "Hamish", "Imogen", "Jarek"),
    *("Kit", "Leila", "Morag", "Nate", "Olwen", "Priya", "Quentin", "Rosa", "Stan", "Tilly"),
)


def _outcome(rng: random.Random, part: Part) -> str:
    if rng.random() < part.planted:
        return "fixed"
    return "advice" if rng.random() < 0.35 else "beyond"


def past_sessions(first_upcoming: date, count: int) -> list[date]:
    """Every other Saturday, going back, oldest first."""
    return [first_upcoming - timedelta(days=14 * k) for k in range(count, 0, -1)]


def next_saturday(today: date) -> date:
    return today + timedelta(days=(5 - today.weekday()) % 7)


def ledger_entries(first_upcoming: date, sessions: int = 78, seed: int = 417) -> list[dict]:
    rng = random.Random(seed)
    # Radios are rare and jumpers are common, so some parts have hardly been tried.
    popularity = [0.21, 0.13, 0.17, 0.09, 0.14, 0.26]
    entries = []
    for day in past_sessions(first_upcoming, sessions):
        for n in range(rng.randint(14, 29)):
            item: Item = rng.choices(ITEMS, popularity)[0]
            part = rng.choices(item.parts, [p.share for p in item.parts])[0]
            outcome = _outcome(rng, part)
            fixes, advice, beyond = NOTES[item.id, part.id]
            note = {"fixed": rng.choice(fixes), "advice": advice, "beyond": beyond}[outcome]
            able = [name for name, skills in REPAIRERS.items() if item.skill in skills]
            entries.append(
                {
                    "_id": f"{day.isoformat()}:{n:02d}",
                    "date": day.isoformat(),
                    "item": item.id,
                    "part": part.id,
                    "outcome": outcome,
                    "repairer": rng.choice(able),
                    "note": note,
                    "words": words(note),
                }
            )
    return entries


def session_slots(day: date, team: tuple[str, ...]) -> list[dict]:
    return [
        {
            "_id": f"{day.isoformat()}:{name.lower()}:{start.replace(':', '')}",
            "session": day.isoformat(),
            "start": start,
            "repairer": name,
            "skills": list(REPAIRERS[name]),
            "flex": len(REPAIRERS[name]),
            "status": "open",
            "booking": None,
        }
        for name in team
        for start in STARTS
    ]


def seed(db: Database, today: date, *, demo_bookings: bool) -> dict:
    rng = random.Random(90)
    first = next_saturday(today)
    entries = ledger_entries(first)
    db.repairs.insert_many(entries)
    slots = []
    for k, team in enumerate(TEAMS):
        slots += session_slots(first + timedelta(days=14 * k), team)
    if demo_bookings:
        _fill(rng, slots, first)
    db.slots.insert_many(slots)
    return {"repairs": len(entries), "slots": len(slots)}


def _fill(rng: random.Random, slots: list[dict], first: date) -> None:
    """Books most of today's session and some of the next one, for the demo."""
    refs = iter(rng.sample(range(1000, 9999), 60))
    demo_ticket = f"{first.isoformat()}:des:1030"
    for slot in slots:
        busy = 0.62 if slot["session"] == first.isoformat() else 0.3
        if slot["_id"] != demo_ticket and rng.random() > busy:
            continue
        if slot["session"] > (first + timedelta(days=14)).isoformat():
            continue
        item = rng.choice([i for i in ITEMS if i.skill in slot["skills"]])
        part = rng.choices(item.parts, [p.share for p in item.parts])[0]
        ref, token = f"PC-{next(refs)}", f"SEED-{slot['_id']}"
        if slot["_id"] == demo_ticket:
            item = next(i for i in ITEMS if i.id == "lamp")
            part = item.parts[2]
            ref, token = DEMO_TICKET_REF, DEMO_TICKET_TOKEN
        slot["status"] = "booked"
        slot["booking"] = {
            "ref": ref,
            "token_hash": digest(token),
            "key": f"seed:{slot['_id']}",
            "item": item.id,
            "part": part.id,
            "name": rng.choice(VISITORS),
            "note": part.symptom if rng.random() < 0.5 else "",
            "at": f"{(first - timedelta(days=rng.randint(1, 9))).isoformat()}T19:00:00+00:00",
        }

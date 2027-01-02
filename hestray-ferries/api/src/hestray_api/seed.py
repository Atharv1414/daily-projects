"""Three weeks of invented bookings, made by asking the same question a customer asks."""

from __future__ import annotations

import random
from datetime import date, timedelta

from sqlalchemy import insert, select
from sqlalchemy.engine import Engine

from . import ship
from .bookings import ALPHABET, open_days
from .config import Settings
from .db import bookings, sailings
from .packing import Item, pack
from .timetable import DAYS_OPEN

MIX = (("car", 52), ("roofbox", 14), ("van", 9), ("camper", 11), ("caravan", 4), ("lorry", 6),
       ("motorbike", 4))  # fmt: skip
JOURNEYS = (((0, 1), 52), ((0, 2), 26), ((1, 2), 22))
SEEDED_DAYS = 21


def random_item(rng: random.Random, key: str) -> tuple[Item, str]:
    code = rng.choices([c for c, _ in MIX], [w for _, w in MIX])[0]
    kind = ship.VEHICLES[code]
    length = round(rng.gauss(kind.length, kind.length * 0.06) / 5) * 5
    length = min(kind.longest, max(kind.shortest, length))
    board, alight = rng.choices([j for j, _ in JOURNEYS], [w for _, w in JOURNEYS])[0]
    return Item(key, length, kind.height, board, alight), code


def demand(rng: random.Random, day: date, departs: str) -> int:
    """How many vehicles ask for a place. Friday evenings and Saturdays are the worst."""
    base = {4: 27, 5: 30, 6: 22}.get(day.weekday(), 15)
    if day.weekday() == 4 and departs > "16:00":
        base += 14
    if departs < "08:00":
        base -= 5
    return max(0, round(rng.gauss(base, 4)))


def seed(engine: Engine, settings: Settings, rng_seed: int = 5) -> int:
    """Fills an empty database. Does nothing if there are bookings already."""
    rng = random.Random(rng_seed)
    today = settings.clock().date()
    open_days(engine, today, DAYS_OPEN)
    made = 0
    with engine.begin() as conn:
        if conn.execute(select(bookings.c.id).limit(1)).first():
            return 0
        last = today + timedelta(days=SEEDED_DAYS - 1)
        days = select(sailings).where(sailings.c.sail_date.between(today, last))
        taken: set[str] = set()
        for sailing in conn.execute(days.order_by(sailings.c.code)).mappings().all():
            items: list[Item] = []
            kinds: dict[str, str] = {}
            lanes: dict[str, int] = {}
            for _ in range(demand(rng, sailing["sail_date"], sailing["departs"])):
                reference = "".join(rng.choices(ALPHABET, k=6))
                if reference in taken:
                    continue
                item, code = random_item(rng, reference)
                packing = pack(ship.LANES, [*items, item], lanes)
                if not packing.fits:
                    continue
                taken.add(reference)
                items.append(item)
                kinds[reference] = code
                lanes = packing.lanes
            rows = []
            for item in items:
                people = min(9, 1 + rng.choices((0, 1, 2, 3), (40, 35, 15, 10))[0])
                rows.append(
                    {
                        "reference": item.key,
                        "code_hash": "0" * 64,  # matches no code, so nobody can open these
                        "sailing_id": sailing["id"],
                        "status": "confirmed",
                        "board": item.board,
                        "alight": item.alight,
                        "passengers": people,
                        "vehicle": kinds[item.key],
                        "length_cm": item.length,
                        "height_cm": item.height,
                        "lane": lanes[item.key],
                        "name": "Invented Passenger",
                        "email": "nobody@example.org",
                        "fare_pence": ship.fare_pence(len(item.legs), people, item.length),
                        "created_at": settings.clock(),
                    }
                )
            if rows:
                conn.execute(insert(bookings), rows)
            made += len(rows)
    return made

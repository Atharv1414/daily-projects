"""Deterministic demo data: nine riders, six weeks of delivered history and a live board.

History is generated through the real pricing and routing code and respects slot
capacity, so the stats page and the database constraints agree with each other.
"""

from __future__ import annotations

import random
from collections import Counter
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.engine import Engine

from . import slots as slot_service
from .config import Settings
from .db import job_events, jobs, riders, slots
from .pricing import quote
from .security import check_digit, hash_pin, new_tracking_code

DEMO_PIN = "2468"
RIDERS: tuple[tuple[str, str], ...] = (
    ("Aisha Khan", "trike"),
    ("Tom Brierley", "two_wheel"),
    ("Priya Shah", "trike"),
    ("Dan Whitworth", "two_wheel"),
    ("Mei Lin", "two_wheel"),
    ("Callum Reid", "two_wheel"),
    ("Joy Adeyemi", "trike"),
    ("Kofi Mensah", "two_wheel"),
    ("Ellie Fairbairn", "two_wheel"),
)
# Busy places weigh more: the market traders, the station and the infirmary send most.
PLACE_WEIGHTS = {
    "market": 9,
    "station": 7,
    "infirmary": 6,
    "uni": 5,
    "brewery": 5,
    "mills": 4,
    "quay": 3,
    "docks": 3,
    "retail": 3,
    "castle": 2,
    "heights": 3,
    "park": 1,
    "grange": 2,
    "canal": 2,
}
SIZE_MIX = (("envelope", 30), ("parcel", 48), ("crate", 15), ("bulky", 7))
SPEED_MIX = (("scheduled", 62), ("same_day", 27), ("express", 11))
FIRST_NAMES = ("Sam", "Alex", "Jo", "Chris", "Nadia", "Omar", "Ruth", "Ben", "Hana", "Lewis")
BUSINESSES = (
    "Corn Market Cheese Co",
    "Kelder Print Works",
    "Hop Lane Bakery",
    "Mills Florist",
    "Royal Infirmary Pathology",
    "Ashby Heights Pharmacy",
    "Station Bike Hub",
    "University Library",
    "Old Brewery Taproom",
    "Quay Street Books",
)


def sample_code(body: str) -> str:
    return f"SS-{body}{check_digit(body)}"


# Fixed codes so the README, the contract and the browser tests can point at them.
SAMPLE_ON_ITS_WAY = sample_code("7HQ2M")
SAMPLE_DELIVERED = sample_code("4FX9R")
SAMPLE_BOOKED = sample_code("B6WTN")


def _weighted(rng: random.Random, mix: tuple[tuple[str, int], ...]) -> str:
    return rng.choices([k for k, _ in mix], weights=[w for _, w in mix], k=1)[0]


def _two_places(rng: random.Random) -> tuple[str, str]:
    names = list(PLACE_WEIGHTS)
    weights = list(PLACE_WEIGHTS.values())
    while True:
        a, b = rng.choices(names, weights=weights, k=2)
        if a != b:
            return a, b


def _kg(rng: random.Random, size: str) -> int:
    return {
        "envelope": rng.randint(1, 2),
        "parcel": rng.randint(1, 15),
        "crate": rng.randint(8, 60),
        "bulky": rng.randint(30, 120),
    }[size]


def seed(engine: Engine, settings: Settings, seed_value: int = 2026) -> dict[str, int]:
    rng = random.Random(seed_value)
    now = settings.now()
    today = now.date()
    history_days = 42
    with engine.begin() as conn:
        if conn.execute(select(riders.c.id).limit(1)).first() is not None:
            return {"riders": 0, "jobs": 0}
        for name, bike in RIDERS:
            salt = f"{rng.getrandbits(128):032x}"
            conn.execute(
                riders.insert().values(
                    name=name,
                    bike=bike,
                    pin_salt=salt,
                    pin_hash=hash_pin(DEMO_PIN, salt),
                    max_active=3,
                    active=1,
                )
            )
        rider_rows = conn.execute(select(riders.c.id, riders.c.bike)).all()
        slot_service.ensure_slots(
            conn, settings, today - timedelta(days=history_days), history_days + 15
        )
        slot_rows = conn.execute(select(slots)).all()

    by_day_bike: dict[tuple[Any, str], list[Any]] = {}
    for s in slot_rows:
        by_day_bike.setdefault((s.day, s.bike), []).append(s)
    booked: Counter[int] = Counter()
    trikes = [r.id for r in rider_rows if r.bike == "trike"]
    everyone = [r.id for r in rider_rows]
    job_rows: list[dict[str, Any]] = []
    events: list[tuple[int, str, int | None, datetime, str]] = []  # (job index, ...)
    codes: set[str] = set()

    def make_job(
        slot: Any,
        status: str,
        rider_id: int | None,
        code: str | None = None,
        size: str | None = None,
        speed: str | None = None,
        places: tuple[str, str] | None = None,
    ) -> int:
        size = size or _weighted(rng, SIZE_MIX)
        if slot.bike == "trike" and size not in ("crate", "bulky"):
            size = rng.choice(("crate", "bulky"))
        if slot.bike == "two_wheel" and size in ("crate", "bulky"):
            size = rng.choice(("envelope", "parcel"))
        speed = speed or _weighted(rng, SPEED_MIX)
        pickup, dropoff = places or _two_places(rng)
        kg = _kg(rng, size)
        q = quote(pickup, dropoff, size, kg, speed)
        code = code or new_tracking_code(rng)  # type: ignore[arg-type]
        while code in codes:
            code = new_tracking_code(rng)  # type: ignore[arg-type]
        codes.add(code)
        created = slot.starts_at - timedelta(hours=rng.randint(1, 30))
        if speed != "scheduled":
            created = slot.starts_at - timedelta(minutes=rng.randint(5, 60))
        created = min(created, now - timedelta(minutes=1))
        index = len(job_rows)
        delivered_at = None
        timeline: list[tuple[str, datetime]] = [("booked", created)]
        if status in ("claimed", "picked_up", "delivered"):
            claimed_at = max(created, slot.starts_at - timedelta(minutes=rng.randint(5, 40)))
            claimed_at = min(claimed_at, now)
            timeline.append(("claimed", claimed_at))
        if status in ("picked_up", "delivered"):
            picked = min(slot.starts_at + timedelta(minutes=rng.randint(5, 50)), now)
            timeline.append(("picked_up", max(picked, timeline[-1][1])))
        if status == "delivered":
            late = rng.random() < 0.08
            minutes = rng.randint(125, 170) if late else rng.randint(30, 115)
            delivered_at = slot.starts_at + timedelta(minutes=minutes)
            timeline.append(("delivered", max(delivered_at, timeline[-1][1])))
            delivered_at = timeline[-1][1]
        p = q.price
        job_rows.append(
            {
                "code": code,
                "slot_id": slot.id,
                "pickup": pickup,
                "dropoff": dropoff,
                "size": size,
                "kg": kg,
                "speed": speed,
                "bike": q.bike,
                "distance_m": q.route.distance_m,
                "climb_m": q.route.climb_m,
                "subtotal_pence": p.subtotal_pence,
                "vat_pence": p.vat_pence,
                "total_pence": p.total_pence,
                "rider_pay_pence": p.rider_pay_pence,
                "co2e_g": p.co2e_saved_g,
                "sender_name": rng.choice(BUSINESSES),
                "recipient_name": f"{rng.choice(FIRST_NAMES)} {rng.choice('ABCDEFGHJKLMNPRSTW')}.",
                "notes": "",
                "status": status,
                "rider_id": rider_id,
                "idempotency_key": f"seed-{seed_value}-{index:06d}",
                "request_hash": "seed",
                "version": len(timeline),
                "created_at": created,
                "updated_at": timeline[-1][1],
                "delivered_at": delivered_at,
            }
        )
        for state, at in timeline:
            events.append((index, state, rider_id if state != "booked" else None, at, ""))
        booked[slot.id] += 1
        return index

    def free_slot(day: Any, bike: str, finished: bool) -> Any | None:
        options = [
            s
            for s in by_day_bike.get((day, bike), [])
            if booked[s.id] < s.capacity and ((s.ends_at <= now) == finished)
        ]
        return rng.choice(options) if options else None

    # History: every open day up to now, more on weekdays than Saturdays.
    for offset in range(history_days, -1, -1):
        day = today - timedelta(days=offset)
        if day.weekday() == 6:
            continue
        target = rng.randint(20, 32) if day.weekday() < 5 else rng.randint(12, 18)
        for _ in range(target):
            bike = "trike" if rng.random() < 0.22 else "two_wheel"
            slot = free_slot(day, bike, finished=True)
            if slot is None:
                continue
            rider = rng.choice(trikes) if bike == "trike" else rng.choice(everyone)
            make_job(slot, "delivered", rider)

    # The live board: today's slots that have not ended yet, and tomorrow's.
    live: list[tuple[Any, str]] = []
    for day in (today, today + timedelta(days=1), today + timedelta(days=2)):
        for bike, count in (("two_wheel", 9), ("trike", 3)):
            for _ in range(count):
                slot = free_slot(day, bike, finished=False)
                if slot is not None:
                    live.append((slot, bike))
    current = [s for s, _ in live if s.starts_at <= now < s.ends_at]
    for i, (slot, bike) in enumerate(live):
        status, rider = "booked", None
        if i < 3 and slot in current:
            status = "picked_up" if i == 0 else "claimed"
            rider = trikes[i % len(trikes)] if bike == "trike" else everyone[1 + i]
        make_job(slot, status, rider)

    # Fixed sample jobs for the demo pages and browser tests.
    anchor = next(
        (s for s in by_day_bike.get((today, "two_wheel"), []) if s.starts_at <= now < s.ends_at),
        by_day_bike[(today, "two_wheel")][0] if (today, "two_wheel") in by_day_bike else None,
    )
    if anchor is not None and booked[anchor.id] < anchor.capacity:
        make_job(
            anchor,
            "picked_up",
            everyone[0],
            SAMPLE_ON_ITS_WAY,
            "parcel",
            "same_day",
            ("market", "heights"),
        )
    past = next(
        (
            s
            for s in reversed(slot_rows)
            if s.ends_at <= now and booked[s.id] < s.capacity and s.bike == "two_wheel"
        ),
        None,
    )
    if past is not None:
        make_job(
            past,
            "delivered",
            everyone[3],
            SAMPLE_DELIVERED,
            "envelope",
            "scheduled",
            ("station", "uni"),
        )
    upcoming = next(
        (
            s
            for s in slot_rows
            if s.starts_at > now + timedelta(hours=3)
            and booked[s.id] < s.capacity
            and s.bike == "two_wheel"
        ),
        None,
    )
    if upcoming is not None:
        make_job(
            upcoming, "booked", None, SAMPLE_BOOKED, "parcel", "scheduled", ("quay", "infirmary")
        )

    with engine.begin() as conn:
        ids: list[int] = []
        for row in job_rows:  # one by one: we need each new id for its events
            ids.append(conn.execute(jobs.insert().values(**row)).inserted_primary_key[0])
        if events:
            conn.execute(
                job_events.insert(),
                [
                    {"job_id": ids[i], "status": st, "rider_id": rid, "at": at, "note": note}
                    for i, st, rid, at, note in events
                ],
            )
        for slot_id, count in booked.items():
            conn.execute(update(slots).where(slots.c.id == slot_id).values(booked=count))
    return {"riders": len(RIDERS), "jobs": len(job_rows)}

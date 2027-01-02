"""Booking, standby and cancelling. Every change to a sailing happens while holding its row."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import re
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import insert, select, update
from sqlalchemy.engine import Connection, Engine, RowMapping
from sqlalchemy.exc import IntegrityError

from . import ship, timetable
from .config import Settings
from .db import bookings, idempotency_keys, sailings
from .errors import Closed, Invalid, KeyReused, NoRoom, NotFound
from .packing import LEGS, Item, Packing, pack, positions

log = logging.getLogger("hestray.bookings")

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # nothing that looks like something else
CHECK_IN = timedelta(minutes=30)
NEW = "new"


@dataclass(frozen=True)
class Vehicle:
    type: str
    length_cm: int
    height_cm: int


@dataclass(frozen=True)
class Trip:
    origin: str
    destination: str
    passengers: int
    vehicle: Vehicle | None = None


@dataclass(frozen=True)
class Answer:
    fits: bool
    reason: str  # "", "deck", "passengers" or "too_big"
    packing: Packing
    items: list[Item]


def check_trip(trip: Trip, direction: str) -> tuple[int, int]:
    legs = ship.stops(direction, trip.origin, trip.destination)
    if legs is None:
        raise Invalid("This sailing does not go that way.")
    if not 1 <= trip.passengers <= 9:
        raise Invalid("Book for between one and nine people. For more, ring the pier office.")
    if trip.vehicle:
        kind = ship.VEHICLES.get(trip.vehicle.type)
        if kind is None:
            raise Invalid("We don't know that kind of vehicle.")
        if not kind.shortest <= trip.vehicle.length_cm <= kind.longest:
            raise Invalid(
                f"A {kind.name.lower()} should be between {kind.shortest / 100:g} and "
                f"{kind.longest / 100:g} metres long. Check the length, or pick another vehicle."
            )
        if not 80 <= trip.vehicle.height_cm <= ship.TALLEST:
            raise Invalid(
                f"The highest vehicle we can carry is {ship.TALLEST / 100:g} metres, "
                "including anything on the roof."
            )
    return legs


def find_sailing(conn: Connection, code: str, lock: bool = False) -> RowMapping:
    query = select(sailings).where(sailings.c.code == code)
    row = conn.execute(query.with_for_update() if lock else query).mappings().first()
    if row is None:
        raise NotFound("There is no sailing with that number.")
    return row


def is_open(row: RowMapping, board: int, settings: Settings) -> bool:
    leaves = timetable.call_time(row["sail_date"], row["departs"], row["direction"], board, False)
    return settings.clock() + CHECK_IN <= leaves


def confirmed(conn: Connection, sailing_id: int) -> list[RowMapping]:
    query = (
        select(bookings)
        .where(bookings.c.sailing_id == sailing_id, bookings.c.status == "confirmed")
        .order_by(bookings.c.id)
    )
    return list(conn.execute(query).mappings())


def as_item(row: RowMapping) -> Item:
    return Item(row["reference"], row["length_cm"], row["height_cm"], row["board"], row["alight"])


def busiest(rows: list[RowMapping], board: int, alight: int) -> int:
    """Most people aboard on any leg of this journey."""
    return max(
        sum(r["passengers"] for r in rows if r["board"] <= leg < r["alight"])
        for leg in range(board, alight)
    )


def try_trip(rows: list[RowMapping], trip: Trip, legs: tuple[int, int]) -> Answer:
    """Would this booking fit beside the confirmed ones?"""
    board, alight = legs
    booked = [as_item(r) for r in rows if r["vehicle"]]
    current = {r["reference"]: r["lane"] for r in rows if r["vehicle"]}
    as_is = Packing("fits", dict(current))
    if busiest(rows, board, alight) + trip.passengers > ship.MOST_PASSENGERS:
        return Answer(False, "passengers", as_is, booked)
    if trip.vehicle is None:
        return Answer(True, "", as_is, booked)
    item = Item(NEW, trip.vehicle.length_cm, trip.vehicle.height_cm, board, alight)
    packing = pack(ship.LANES, [*booked, item], current)
    if packing.fits:
        return Answer(True, "", packing, [*booked, item])
    return Answer(False, "deck", as_is, booked)


def layout(answer: Answer, rows: list[RowMapping]) -> list[list[dict[str, Any]]]:
    """The deck on each leg, for drawing. Holds no names, references or number plates."""
    kinds = {r["reference"]: r["vehicle"] for r in rows}
    alights = {i.key: i.alight for i in answer.items}
    return [
        [
            {
                "lane": s.lane,
                "start_cm": s.start,
                "length_cm": s.length,
                "vehicle": kinds.get(s.key),
                "alight": alights[s.key],
                "yours": s.key == NEW,
            }
            for s in positions(answer.items, answer.packing.lanes, leg)
        ]
        for leg in range(LEGS)
    ]


def _code_hash(settings: Settings, reference: str, code: str) -> str:
    message = f"{reference}:{code.strip().upper()}".encode()
    return hmac.new(settings.secret.encode(), message, hashlib.sha256).hexdigest()


def _word(settings: Settings, length: int) -> str:
    return "".join(settings.random.choice(ALPHABET) for _ in range(length))


def check_contact(name: str, email: str) -> tuple[str, str]:
    name, email = " ".join(name.split()), email.strip().lower()
    if len(name) < 2:
        raise Invalid("Tell us who the booking is for.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise Invalid("That email address doesn't look complete.")
    return name, email


def _save_lanes(conn: Connection, rows: list[RowMapping], lanes: dict[str, int]) -> int:
    moved = [r for r in rows if r["vehicle"] and lanes[r["reference"]] != r["lane"]]
    for row in moved:
        conn.execute(
            update(bookings).where(bookings.c.id == row["id"]).values(lane=lanes[row["reference"]])
        )
    return len(moved)


def book(
    engine: Engine,
    settings: Settings,
    sailing_code: str,
    trip: Trip,
    name: str,
    email: str,
    standby: bool,
    key: str,
) -> dict[str, Any]:
    """Confirms a booking, or puts it on standby if asked to. Repeating a key repeats the answer."""
    name, email = check_contact(name, email)
    request = json.dumps([sailing_code, asdict(trip), name, email, standby], sort_keys=True)
    request_hash = hashlib.sha256(request.encode()).hexdigest()
    try:
        with engine.begin() as conn:
            sailing = find_sailing(conn, sailing_code, lock=True)
            if earlier := _earlier_answer(conn, key, request_hash):
                return earlier
            response = _book_locked(conn, settings, sailing, trip, name, email, standby)
            conn.execute(
                insert(idempotency_keys).values(
                    key=key,
                    request_hash=request_hash,
                    response=json.dumps(response),
                    created_at=settings.clock(),
                )
            )
            return response
    except IntegrityError:
        # Two requests with one key for different sailings don't share a lock. One of them loses.
        with engine.begin() as conn:
            if earlier := _earlier_answer(conn, key, request_hash):
                return earlier
        raise


def _earlier_answer(conn: Connection, key: str, request_hash: str) -> dict[str, Any] | None:
    row = (
        conn.execute(select(idempotency_keys).where(idempotency_keys.c.key == key))
        .mappings()
        .first()
    )
    if row is None:
        return None
    if row["request_hash"] != request_hash:
        raise KeyReused("That request key was already used for a different booking.")
    return json.loads(row["response"])


def _book_locked(
    conn: Connection,
    settings: Settings,
    sailing: RowMapping,
    trip: Trip,
    name: str,
    email: str,
    standby: bool,
) -> dict[str, Any]:
    board, alight = check_trip(trip, sailing["direction"])
    if not is_open(sailing, board, settings):
        raise Closed("Booking for this sailing has closed. It closes 30 minutes before it leaves.")
    rows = confirmed(conn, sailing["id"])
    answer = try_trip(rows, trip, (board, alight))
    if not answer.fits and not standby:
        raise NoRoom(
            "The ferry is full for that many people."
            if answer.reason == "passengers"
            else "Somebody booked just before you, and your vehicle no longer fits."
        )
    reference, code = _word(settings, 6), _word(settings, 8)
    lane = answer.packing.lanes.get(NEW) if answer.fits else None
    moved = _save_lanes(conn, rows, answer.packing.lanes) if answer.fits else 0
    fare = ship.fare_pence(
        alight - board, trip.passengers, trip.vehicle.length_cm if trip.vehicle else None
    )
    status = "confirmed" if answer.fits else "standby"
    conn.execute(
        insert(bookings).values(
            reference=reference,
            code_hash=_code_hash(settings, reference, code),
            sailing_id=sailing["id"],
            status=status,
            board=board,
            alight=alight,
            passengers=trip.passengers,
            vehicle=trip.vehicle.type if trip.vehicle else None,
            length_cm=trip.vehicle.length_cm if trip.vehicle else None,
            height_cm=trip.vehicle.height_cm if trip.vehicle else None,
            lane=lane,
            name=name,
            email=email,
            fare_pence=fare,
            created_at=settings.clock(),
        )
    )
    log.info("booked", extra={"reference": reference, "status": status, "moved": moved})
    return {"reference": reference, "code": code, "status": status, "fare_pence": fare}


def _find_booking(
    conn: Connection, settings: Settings, reference: str, code: str
) -> tuple[RowMapping, RowMapping]:
    """The same answer for a wrong reference and a wrong code, so neither can be guessed alone."""
    reference = reference.strip().upper()
    row = conn.execute(select(bookings).where(bookings.c.reference == reference)).mappings().first()
    given = _code_hash(settings, reference, code)
    if not hmac.compare_digest(given, row["code_hash"] if row else "0" * 64) or row is None:
        raise NotFound("We can't find a booking with that reference and code.")
    sailing = (
        conn.execute(select(sailings).where(sailings.c.id == row["sailing_id"])).mappings().one()
    )
    return row, sailing


def view(engine: Engine, settings: Settings, reference: str, code: str) -> dict[str, Any]:
    with engine.connect() as conn:
        row, sailing = _find_booking(conn, settings, reference, code)
        ahead = None
        if row["status"] == "standby":
            queue = select(bookings.c.id).where(
                bookings.c.sailing_id == row["sailing_id"],
                bookings.c.status == "standby",
                bookings.c.id < row["id"],
            )
            ahead = len(conn.execute(queue).all())
        calls = ship.route(sailing["direction"])
        leaves = timetable.call_time(
            sailing["sail_date"], sailing["departs"], sailing["direction"], row["board"], False
        )
        arrives = timetable.call_time(
            sailing["sail_date"], sailing["departs"], sailing["direction"], row["alight"], True
        )
        return {
            "reference": row["reference"],
            "status": row["status"],
            "sailing": sailing["code"],
            "origin": calls[row["board"]],
            "destination": calls[row["alight"]],
            "leaves": leaves.isoformat(timespec="minutes"),
            "arrives": arrives.isoformat(timespec="minutes"),
            "passengers": row["passengers"],
            "vehicle": row["vehicle"],
            "length_cm": row["length_cm"],
            "height_cm": row["height_cm"],
            "fare_pence": row["fare_pence"],
            "name": row["name"],
            "standby_ahead": ahead,
            "can_cancel": row["status"] != "cancelled" and is_open(sailing, row["board"], settings),
        }


def cancel(engine: Engine, settings: Settings, reference: str, code: str) -> dict[str, Any]:
    """Cancels, then offers the space to standby in the order they joined."""
    with engine.begin() as conn:
        row, sailing = _find_booking(conn, settings, reference, code)
        find_sailing(conn, sailing["code"], lock=True)
        # Read again: it may have been cancelled or confirmed while we waited for the lock.
        row, sailing = _find_booking(conn, settings, reference, code)
        if row["status"] == "cancelled":
            return {"status": "cancelled", "confirmed_from_standby": 0}
        if not is_open(sailing, row["board"], settings):
            raise Closed("It is too late to cancel online. Please tell the crew at the pier.")
        conn.execute(
            update(bookings).where(bookings.c.id == row["id"]).values(status="cancelled", lane=None)
        )
        promoted = _promote(conn, sailing) if row["status"] == "confirmed" else 0
        log.info("cancelled", extra={"reference": row["reference"], "promoted": promoted})
        return {"status": "cancelled", "confirmed_from_standby": promoted}


def _promote(conn: Connection, sailing: RowMapping) -> int:
    """First come, first served, but somebody who doesn't fit doesn't hold up those who do."""
    waiting = conn.execute(
        select(bookings)
        .where(bookings.c.sailing_id == sailing["id"], bookings.c.status == "standby")
        .order_by(bookings.c.id)
    ).mappings()
    calls = ship.route(sailing["direction"])
    promoted = 0
    for row in list(waiting):
        vehicle = (
            Vehicle(row["vehicle"], row["length_cm"], row["height_cm"]) if row["vehicle"] else None
        )
        trip = Trip(calls[row["board"]], calls[row["alight"]], row["passengers"], vehicle)
        rows = confirmed(conn, sailing["id"])
        answer = try_trip(rows, trip, (row["board"], row["alight"]))
        if not answer.fits:
            continue
        _save_lanes(conn, rows, answer.packing.lanes)
        conn.execute(
            update(bookings)
            .where(bookings.c.id == row["id"])
            .values(status="confirmed", lane=answer.packing.lanes.get(NEW))
        )
        promoted += 1
    return promoted


def open_days(engine: Engine, first: date, days: int) -> int:
    """Adds any sailings that are missing from these days. Safe to run as often as you like."""
    added = 0
    with engine.begin() as conn:
        last = first + timedelta(days=days - 1)
        known = set(
            conn.execute(
                select(sailings.c.code).where(sailings.c.sail_date.between(first, last))
            ).scalars()
        )
        for n in range(days):
            for planned in timetable.sailings_on(first + timedelta(days=n)):
                if planned.code not in known:
                    conn.execute(insert(sailings).values(**asdict(planned)))
                    added += 1
    return added

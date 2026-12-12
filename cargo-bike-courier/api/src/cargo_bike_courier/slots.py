"""Two-hour collection slots per bike class, and capacity that cannot be overbooked.

Capacity is reserved with one conditional UPDATE (``booked = booked + 1 WHERE booked <
capacity``) instead of read-then-write. The CHECK constraint is the backstop. Two people
racing for the last place in a slot cannot both win, on MySQL or SQLite.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.engine import Connection

from .config import Settings
from .db import slots
from .errors import SlotUnavailable

START_HOURS = (8, 10, 12, 14, 16)  # 08:00-18:00, Monday to Saturday
OPEN_WEEKDAYS = {0, 1, 2, 3, 4, 5}


def bike_class(job_bike: str) -> str:
    """Envelopes and parcels go on two-wheelers; crates and bulky loads need a trike."""
    return "trike" if job_bike == "trike" else "two_wheel"


def ensure_slots(conn: Connection, settings: Settings, first: date, days: int) -> int:
    """Creates any missing slots for the days given. Safe to run concurrently."""
    existing = {
        (row.day, row.start_hour, row.bike)
        for row in conn.execute(
            select(slots.c.day, slots.c.start_hour, slots.c.bike).where(
                and_(slots.c.day >= first, slots.c.day < first + timedelta(days=days))
            )
        )
    }
    created = 0
    for offset in range(days):
        day = first + timedelta(days=offset)
        if day.weekday() not in OPEN_WEEKDAYS:
            continue
        for hour in START_HOURS:
            for bike, capacity in (
                ("two_wheel", settings.two_wheel_capacity),
                ("trike", settings.trike_capacity),
            ):
                if (day, hour, bike) in existing:
                    continue
                starts = datetime.combine(day, time(hour))
                # INSERT IGNORE / OR IGNORE: if another process created the slot first, the
                # unique constraint wins and this row is skipped without failing the
                # surrounding transaction.
                result = conn.execute(
                    slots.insert()
                    .prefix_with("IGNORE", dialect="mysql")
                    .prefix_with("OR IGNORE", dialect="sqlite")
                    .values(
                        day=day,
                        start_hour=hour,
                        bike=bike,
                        starts_at=starts,
                        ends_at=starts + timedelta(hours=2),
                        capacity=capacity,
                        booked=0,
                    )
                )
                created += max(result.rowcount, 0)
    return created


def _row(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "day": row.day.isoformat(),
        "start_hour": row.start_hour,
        "label": f"{row.start_hour:02d}:00-{row.start_hour + 2:02d}:00",
        "bike": row.bike,
        "capacity": row.capacity,
        "remaining": row.capacity - row.booked,
    }


def list_slots(conn: Connection, settings: Settings, day: date, job_bike: str) -> list[dict]:
    """Bookable scheduled slots on a day, with remaining places."""
    now = settings.now()
    if day < now.date() or day > now.date() + timedelta(days=settings.booking_horizon_days):
        return []
    ensure_slots(conn, settings, day, 1)
    rows = conn.execute(
        select(slots)
        .where(and_(slots.c.day == day, slots.c.bike == bike_class(job_bike)))
        .order_by(slots.c.start_hour)
    )
    cutoff = now + timedelta(minutes=settings.lead_minutes)
    return [_row(r) | {"open": r.starts_at >= cutoff} for r in rows]


def pick_slot(
    conn: Connection, settings: Settings, speed: str, job_bike: str, slot_id: int | None
) -> Any:
    """Chooses the slot a booking goes into (without reserving it)."""
    now = settings.now()
    klass = bike_class(job_bike)
    if speed == "scheduled":
        if slot_id is None:
            raise SlotUnavailable("choose a collection slot for a scheduled delivery")
        row = conn.execute(select(slots).where(slots.c.id == slot_id)).first()
        if row is None or row.bike != klass:
            raise SlotUnavailable("that slot does not exist for this kind of load")
        if row.starts_at < now + timedelta(minutes=settings.lead_minutes):
            raise SlotUnavailable("that slot starts too soon to book; pick a later one")
        if row.starts_at.date() > now.date() + timedelta(days=settings.booking_horizon_days):
            raise SlotUnavailable("that slot is beyond the booking horizon")
        return row
    ensure_slots(conn, settings, now.date(), 1)
    # Same day: any slot today that has not ended. Express: the current slot or the next
    # one, as long as it starts within the express window.
    query = (
        select(slots)
        .where(and_(slots.c.day == now.date(), slots.c.bike == klass, slots.c.ends_at > now))
        .where(slots.c.booked < slots.c.capacity)
        .order_by(slots.c.starts_at)
    )
    if speed == "express":
        query = query.where(
            slots.c.starts_at <= now + timedelta(minutes=settings.express_window_minutes)
        )
    row = conn.execute(query).first()
    if row is None:
        what = "within 90 minutes" if speed == "express" else "today"
        raise SlotUnavailable(f"no riders free {what}; try a scheduled slot")
    return row


def reserve(conn: Connection, slot_id: int) -> None:
    result = conn.execute(
        update(slots)
        .where(and_(slots.c.id == slot_id, slots.c.booked < slots.c.capacity))
        .values(booked=slots.c.booked + 1)
    )
    if result.rowcount != 1:
        raise SlotUnavailable("that slot has just filled up; pick another")


def release(conn: Connection, slot_id: int) -> None:
    conn.execute(
        update(slots)
        .where(and_(slots.c.id == slot_id, slots.c.booked > 0))
        .values(booked=slots.c.booked - 1)
    )

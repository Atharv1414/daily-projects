"""Quotes: create, revise (optimistic concurrency), fetch, and book a workshop week."""

from __future__ import annotations

import json
import secrets
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, insert, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from . import workshop
from .config import Settings
from .db import bookings, quote_revisions, quotes, workshop_weeks
from .design import Design
from .errors import (
    IdempotencyConflict,
    NotFound,
    QuoteLocked,
    StaleRevision,
    WeekFull,
    WeekNotOffered,
)
from .pricing import price

REF_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L


def new_ref() -> str:
    return "AJ-" + "".join(secrets.choice(REF_ALPHABET) for _ in range(6))


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


def create_quote(
    engine: Engine, design: Design, name: str, email: str, ref: str | None = None
) -> dict[str, Any]:
    priced = price(design)  # raises DesignInvalid before anything is written
    now = _now()
    for _attempt in range(5):  # a clash on the random ref is retried, not surfaced
        candidate = ref or new_ref()
        try:
            with engine.begin() as conn:
                quote_id = conn.execute(
                    insert(quotes).values(
                        ref=candidate,
                        customer_name=name,
                        customer_email=email,
                        status="draft",
                        current_revision=1,
                        created_at=now,
                        updated_at=now,
                    )
                ).inserted_primary_key[0]
                conn.execute(
                    insert(quote_revisions).values(
                        quote_id=quote_id,
                        revision=1,
                        design_json=design.model_dump_json(),
                        total_pence=priced["total_pence"],
                        hours_tenths=priced["workshop_hours_tenths"],
                        note="First drawing",
                        created_at=now,
                    )
                )
            return get_quote(engine, candidate)
        except IntegrityError:
            if ref is not None:
                raise
    raise RuntimeError("could not allocate a unique quote reference")


def revise_quote(
    engine: Engine, ref: str, expected_revision: int, design: Design, note: str = ""
) -> dict[str, Any]:
    """Saves a new revision only if nobody else saved one since `expected_revision`."""
    priced = price(design)
    now = _now()
    with engine.begin() as conn:
        row = conn.execute(select(quotes).where(quotes.c.ref == ref)).mappings().first()
        if row is None:
            raise NotFound(f"no quote {ref}")
        # Conditional update: the WHERE clause is the concurrency check.
        result = conn.execute(
            update(quotes)
            .where(
                quotes.c.id == row["id"],
                quotes.c.current_revision == expected_revision,
                quotes.c.status == "draft",
            )
            .values(current_revision=expected_revision + 1, updated_at=now)
        )
        if result.rowcount != 1:
            if row["status"] != "draft":
                raise QuoteLocked(f"{ref} is booked into the workshop and can no longer change")
            raise StaleRevision(
                f"{ref} is at revision {row['current_revision']}, not {expected_revision}",
                {"current_revision": row["current_revision"]},
            )
        conn.execute(
            insert(quote_revisions).values(
                quote_id=row["id"],
                revision=expected_revision + 1,
                design_json=design.model_dump_json(),
                total_pence=priced["total_pence"],
                hours_tenths=priced["workshop_hours_tenths"],
                note=note[:200],
                created_at=now,
            )
        )
    return get_quote(engine, ref)


def get_quote(engine: Engine, ref: str) -> dict[str, Any]:
    with engine.connect() as conn:
        q = conn.execute(select(quotes).where(quotes.c.ref == ref)).mappings().first()
        if q is None:
            raise NotFound(f"no quote {ref}")
        revs = (
            conn.execute(
                select(quote_revisions)
                .where(quote_revisions.c.quote_id == q["id"])
                .order_by(quote_revisions.c.revision)
            )
            .mappings()
            .all()
        )
        booking = (
            conn.execute(select(bookings).where(bookings.c.quote_id == q["id"])).mappings().first()
        )
    latest = revs[-1]
    design = Design.model_validate_json(latest["design_json"])
    return {
        "ref": q["ref"],
        "customer": {"name": q["customer_name"]},
        "status": q["status"],
        "revision": q["current_revision"],
        "design": design.model_dump(),
        "price": price(design),
        "history": [
            {
                "revision": r["revision"],
                "total_pence": r["total_pence"],
                "note": r["note"],
                "created_at": r["created_at"].isoformat(),
            }
            for r in revs
        ],
        "booking": None
        if booking is None
        else {
            "week_start": booking["week_start"].isoformat(),
            "hours_tenths": booking["hours_tenths"],
        },
    }


def _booking_for_key(engine: Engine, key: str) -> Any:
    with engine.connect() as conn:
        return (
            conn.execute(select(bookings).where(bookings.c.idempotency_key == key))
            .mappings()
            .first()
        )


def book_week(
    engine: Engine,
    settings: Settings,
    ref: str,
    week_start: date,
    idempotency_key: str,
    today: date,
) -> dict[str, Any]:
    """Reserves workshop hours for a quote. Safe to retry with the same idempotency key,
    including two retries racing each other."""
    try:
        _book(engine, settings, ref, week_start, idempotency_key, today)
    except (QuoteLocked, IntegrityError):
        # A concurrent request with the same key may have won; that is a replay, not an
        # error. Anything else is re-raised unchanged.
        existing = _booking_for_key(engine, idempotency_key)
        quote = get_quote(engine, ref)
        if existing is None or quote["booking"] is None:
            raise
        return {"replayed": True, **quote}
    except _Replay:
        return {"replayed": True, **get_quote(engine, ref)}
    return {"replayed": False, **get_quote(engine, ref)}


class _Replay(Exception):
    """Internal signal: this idempotency key already booked this quote."""


def _book(
    engine: Engine,
    settings: Settings,
    ref: str,
    week_start: date,
    idempotency_key: str,
    today: date,
) -> None:
    with engine.begin() as conn:
        q = conn.execute(select(quotes).where(quotes.c.ref == ref)).mappings().first()
        if q is None:
            raise NotFound(f"no quote {ref}")
        existing = (
            conn.execute(select(bookings).where(bookings.c.idempotency_key == idempotency_key))
            .mappings()
            .first()
        )
        if existing is not None:
            if existing["quote_id"] != q["id"]:
                raise IdempotencyConflict("that idempotency key was used for another quote")
            raise _Replay()
        first = workshop.earliest_week(settings, today)
        if week_start < first:
            raise WeekNotOffered(f"the earliest week we can offer is {first.isoformat()}")
        hours = conn.execute(
            select(quote_revisions.c.hours_tenths).where(
                quote_revisions.c.quote_id == q["id"],
                quote_revisions.c.revision == q["current_revision"],
            )
        ).scalar_one()
        locked = conn.execute(
            update(quotes)
            .where(quotes.c.id == q["id"], quotes.c.status == "draft")
            .values(status="booked", updated_at=_now())
        )
        if locked.rowcount != 1:
            raise QuoteLocked(f"{ref} is already booked")
        # Conditional increment: never read-then-write, so two customers cannot both take
        # the last hours in a week.
        reserved = conn.execute(
            update(workshop_weeks)
            .where(
                workshop_weeks.c.week_start == week_start,
                workshop_weeks.c.booked_tenths + hours <= workshop_weeks.c.capacity_tenths,
            )
            .values(booked_tenths=workshop_weeks.c.booked_tenths + hours)
        )
        if reserved.rowcount != 1:
            exists = conn.execute(
                select(func.count()).where(workshop_weeks.c.week_start == week_start)
            ).scalar_one()
            if not exists:
                raise WeekNotOffered(f"we are not taking bookings for {week_start.isoformat()}")
            raise WeekFull(
                f"the week of {week_start.isoformat()} does not have {hours / 10:g} hours left"
            )
        conn.execute(
            insert(bookings).values(
                quote_id=q["id"],
                week_start=week_start,
                hours_tenths=hours,
                idempotency_key=idempotency_key,
                created_at=_now(),
            )
        )


def recent_quotes(engine: Engine, status: str, limit: int = 20) -> list[dict[str, Any]]:
    """Workshop view: newest first. Served by ix_quotes_status_updated."""
    with engine.connect() as conn:
        rows = conn.execute(
            select(quotes.c.ref, quotes.c.status, quotes.c.current_revision, quotes.c.updated_at)
            .where(quotes.c.status == status)
            .order_by(quotes.c.updated_at.desc(), quotes.c.id.desc())
            .limit(limit)
        ).mappings()
        return [
            {
                "ref": r["ref"],
                "status": r["status"],
                "revision": r["current_revision"],
                "updated_at": r["updated_at"].isoformat(),
            }
            for r in rows
        ]


def as_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True)

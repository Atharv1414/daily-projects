"""Booking, tracking and cancelling deliveries.

A booking is idempotent: the client sends an ``Idempotency-Key`` and a retry after a lost
response returns the same job instead of charging twice. The key is bound to a hash of the
request, so reusing a key for a different delivery is an error rather than a silent
duplicate.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, select, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from . import slots as slot_service
from .config import Settings
from .db import job_events, jobs, riders
from .db import slots as slots_table
from .errors import Conflict, IdempotencyMismatch, InvalidParcel, NotFound
from .network import PLACE_BY_ID, easiest_route
from .pricing import quote
from .security import new_tracking_code, normalise_tracking_code


@dataclass(frozen=True, slots=True)
class BookingRequest:
    pickup: str
    dropoff: str
    size: str
    kg: int
    speed: str
    slot_id: int | None
    sender_name: str
    recipient_name: str
    notes: str = ""


def _as_dict(req: BookingRequest) -> dict[str, Any]:
    return {name: getattr(req, name) for name in BookingRequest.__slots__}


def _clean_name(value: str, field: str) -> str:
    text = " ".join(value.split())
    if not 2 <= len(text) <= 80:
        raise InvalidParcel(f"{field} must be 2-80 characters")
    return text


def book(
    engine: Engine, settings: Settings, req: BookingRequest, idempotency_key: str
) -> tuple[dict[str, Any], bool]:
    """Returns (job, created). created is False when the key was seen before."""
    if not 8 <= len(idempotency_key) <= 64:
        raise InvalidParcel("Idempotency-Key must be 8-64 characters")
    sender = _clean_name(req.sender_name, "sender name")
    recipient = _clean_name(req.recipient_name, "recipient name")
    notes = " ".join(req.notes.split())[:240]
    q = quote(req.pickup, req.dropoff, req.size, req.kg, req.speed)
    fingerprint = _fingerprint(req)

    existing = _by_idempotency_key(engine, idempotency_key)
    if existing is not None:
        return _replay(engine, existing, fingerprint), False

    now = settings.now()
    try:
        with engine.begin() as conn:
            slot = slot_service.pick_slot(conn, settings, req.speed, q.bike, req.slot_id)
            slot_service.reserve(conn, slot.id)
            code = _unused_code(conn)
            p = q.price
            result = conn.execute(
                jobs.insert().values(
                    code=code,
                    slot_id=slot.id,
                    pickup=req.pickup,
                    dropoff=req.dropoff,
                    size=req.size,
                    kg=req.kg,
                    speed=req.speed,
                    bike=q.bike,
                    distance_m=q.route.distance_m,
                    climb_m=q.route.climb_m,
                    subtotal_pence=p.subtotal_pence,
                    vat_pence=p.vat_pence,
                    total_pence=p.total_pence,
                    rider_pay_pence=p.rider_pay_pence,
                    co2e_g=p.co2e_saved_g,
                    sender_name=sender,
                    recipient_name=recipient,
                    notes=notes,
                    status="booked",
                    idempotency_key=idempotency_key,
                    request_hash=fingerprint,
                    created_at=now,
                    updated_at=now,
                )
            )
            job_id = result.inserted_primary_key[0]
            conn.execute(job_events.insert().values(job_id=job_id, status="booked", at=now))
    except IntegrityError:
        # Two requests with the same key raced: the loser's transaction rolled back
        # (including its slot reservation) and it returns the winner's job.
        existing = _by_idempotency_key(engine, idempotency_key)
        if existing is None:
            raise
        return _replay(engine, existing, fingerprint), False
    return track(engine, code), True


def _fingerprint(req: BookingRequest) -> str:
    canonical = json.dumps(_as_dict(req), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _by_idempotency_key(engine: Engine, key: str) -> Any:
    with engine.connect() as conn:
        return conn.execute(
            select(jobs.c.code, jobs.c.request_hash).where(jobs.c.idempotency_key == key)
        ).first()


def _replay(engine: Engine, existing: Any, fingerprint: str) -> dict[str, Any]:
    if existing.request_hash != fingerprint:
        raise IdempotencyMismatch("this Idempotency-Key was already used for a different delivery")
    return track(engine, existing.code)


def _unused_code(conn: Connection) -> str:
    rng = secrets.SystemRandom()
    for _ in range(10):
        code = new_tracking_code(rng)
        if conn.execute(select(jobs.c.id).where(jobs.c.code == code)).first() is None:
            return code
    raise Conflict("could not allocate a tracking code")  # pragma: no cover - 32^5 codes


def _iso(value: datetime | None) -> str | None:
    return value.isoformat(timespec="minutes") if value else None


def track(engine: Engine, raw_code: str) -> dict[str, Any]:
    code = normalise_tracking_code(raw_code)
    if code is None:
        raise NotFound("that tracking code is not valid; check for a typo")
    with engine.connect() as conn:
        row = conn.execute(
            select(jobs, slots_table.c.starts_at, slots_table.c.ends_at, riders.c.name)
            .join(slots_table, slots_table.c.id == jobs.c.slot_id)
            .outerjoin(riders, riders.c.id == jobs.c.rider_id)
            .where(jobs.c.code == code)
        ).first()
        if row is None:
            raise NotFound("no delivery has that tracking code")
        events = conn.execute(
            select(job_events.c.status, job_events.c.at, job_events.c.note)
            .where(job_events.c.job_id == row.id)
            .order_by(job_events.c.id)
        ).all()
    route = easiest_route(row.pickup, row.dropoff)
    return {
        "code": row.code,
        "status": row.status,
        "pickup": {"id": row.pickup, "name": PLACE_BY_ID[row.pickup].name},
        "dropoff": {"id": row.dropoff, "name": PLACE_BY_ID[row.dropoff].name},
        "size": row.size,
        "kg": row.kg,
        "speed": row.speed,
        "bike": row.bike,
        "slot": {"starts_at": _iso(row.starts_at), "ends_at": _iso(row.ends_at)},
        "rider": row.name.split()[0] if row.name else None,
        "recipient": row.recipient_name,
        "price": {
            "subtotal_pence": row.subtotal_pence,
            "vat_pence": row.vat_pence,
            "total_pence": row.total_pence,
        },
        "route": route.to_dict(),
        "co2e_saved_g": row.co2e_g,
        "events": [{"status": e.status, "at": _iso(e.at), "note": e.note} for e in events],
        "delivered_at": _iso(row.delivered_at),
    }


def cancel(engine: Engine, settings: Settings, raw_code: str) -> dict[str, Any]:
    """Senders can cancel until a rider claims the job. Cancelling twice is harmless."""
    code = normalise_tracking_code(raw_code)
    if code is None:
        raise NotFound("that tracking code is not valid; check for a typo")
    now = settings.now()
    with engine.begin() as conn:
        row = conn.execute(
            select(jobs.c.id, jobs.c.status, jobs.c.slot_id).where(jobs.c.code == code)
        ).first()
        if row is None:
            raise NotFound("no delivery has that tracking code")
        if row.status != "cancelled":
            result = conn.execute(
                update(jobs)
                .where(and_(jobs.c.id == row.id, jobs.c.status == "booked"))
                .values(status="cancelled", updated_at=now, version=jobs.c.version + 1)
            )
            if result.rowcount != 1:
                raise Conflict(
                    "a rider has already claimed this delivery; call the co-op to stop it"
                )
            slot_service.release(conn, row.slot_id)
            conn.execute(
                job_events.insert().values(
                    job_id=row.id, status="cancelled", at=now, note="cancelled by sender"
                )
            )
    # Read back only after the transaction has committed.
    return track(engine, code)

"""The riders' board: claiming jobs and moving them through the delivery states.

``claim_next`` is the busy path: at 08:00 every rider taps "next job" at once. On MySQL it
takes the earliest open job with ``SELECT ... FOR UPDATE SKIP LOCKED``, so riders never
queue behind each other's row locks and never get the same job. The rider's own row is
locked first, which serialises one rider's taps and makes the "at most N jobs in hand"
rule safe. On SQLite (tests, local dev) the lock clauses are not rendered and correctness
comes from the conditional UPDATE, with a retry when another claim wins.

Every state change is a conditional UPDATE on (id, expected status, rider). If it touches
no row, the job is read again to explain why: not found, someone else's, or wrong state.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.engine import Connection, Engine

from .config import Settings
from .db import job_events, jobs, riders, slots
from .errors import Conflict, Forbidden, NotFound
from .network import PLACE_BY_ID
from .security import normalise_tracking_code

ACTIVE = ("claimed", "picked_up")
TRANSITIONS: dict[str, tuple[str, ...]] = {
    # to: allowed from
    "picked_up": ("claimed",),
    "delivered": ("picked_up",),
    "booked": ("claimed",),  # a rider hands a job back before collecting it
}
SPEED_ORDER = case((jobs.c.speed == "express", 0), (jobs.c.speed == "same_day", 1), else_=2)


def _rider(conn: Connection, rider_id: int, lock: bool = False) -> Any:
    query = select(riders).where(riders.c.id == rider_id)
    if lock:
        query = query.with_for_update()
    row = conn.execute(query).first()
    if row is None or not row.active:
        raise NotFound("no active rider with that id")
    return row


def _eligible(rider_bike: str) -> Any:
    # A trike can carry anything; a two-wheeler only envelopes and parcels.
    return jobs.c.bike != "trike" if rider_bike == "two_wheel" else jobs.c.id.isnot(None)


def _job_summary(row: Any) -> dict[str, Any]:
    return {
        "code": row.code,
        "status": row.status,
        "pickup": PLACE_BY_ID[row.pickup].name,
        "dropoff": PLACE_BY_ID[row.dropoff].name,
        "size": row.size,
        "kg": row.kg,
        "speed": row.speed,
        "bike": row.bike,
        "distance_m": row.distance_m,
        "climb_m": row.climb_m,
        "rider_pay_pence": row.rider_pay_pence,
        "slot": f"{row.starts_at:%a %d %b} {row.starts_at:%H:%M}-{row.ends_at:%H:%M}",
        "starts_at": row.starts_at.isoformat(timespec="minutes"),
    }


def board(engine: Engine, settings: Settings, rider_id: int, limit: int = 20) -> dict[str, Any]:
    now = settings.now()
    with engine.connect() as conn:
        rider = _rider(conn, rider_id)
        base = select(jobs, slots.c.starts_at, slots.c.ends_at).join(
            slots, slots.c.id == jobs.c.slot_id
        )
        open_rows = conn.execute(
            base.where(
                and_(jobs.c.status == "booked", slots.c.ends_at > now, _eligible(rider.bike))
            )
            .order_by(slots.c.starts_at, SPEED_ORDER, jobs.c.id)
            .limit(limit)
        ).all()
        mine = conn.execute(
            base.where(and_(jobs.c.rider_id == rider_id, jobs.c.status.in_(ACTIVE))).order_by(
                slots.c.starts_at, jobs.c.id
            )
        ).all()
        today_pay = conn.execute(
            select(func.coalesce(func.sum(jobs.c.rider_pay_pence), 0), func.count()).where(
                and_(
                    jobs.c.rider_id == rider_id,
                    jobs.c.status == "delivered",
                    jobs.c.delivered_at >= now.replace(hour=0, minute=0, second=0),
                )
            )
        ).one()
    return {
        "rider": {
            "id": rider.id,
            "name": rider.name,
            "bike": rider.bike,
            "max_active": rider.max_active,
        },
        "open": [_job_summary(r) for r in open_rows],
        "mine": [_job_summary(r) for r in mine],
        "today": {"deliveries": today_pay[1], "pay_pence": today_pay[0]},
    }


def _check_capacity(conn: Connection, rider: Any) -> None:
    in_hand = conn.execute(
        select(func.count()).where(and_(jobs.c.rider_id == rider.id, jobs.c.status.in_(ACTIVE)))
    ).scalar_one()
    if in_hand >= rider.max_active:
        raise Conflict(f"you already have {in_hand} jobs in hand; deliver one first")


def _claim_row(conn: Connection, settings: Settings, rider_id: int, job_id: int) -> bool:
    now = settings.now()
    result = conn.execute(
        update(jobs)
        .where(and_(jobs.c.id == job_id, jobs.c.status == "booked"))
        .values(status="claimed", rider_id=rider_id, updated_at=now, version=jobs.c.version + 1)
    )
    if result.rowcount != 1:
        return False
    conn.execute(
        job_events.insert().values(job_id=job_id, status="claimed", rider_id=rider_id, at=now)
    )
    return True


def claim_next(engine: Engine, settings: Settings, rider_id: int) -> dict[str, Any] | None:
    """Claims the earliest open job this rider can carry. None when the board is empty."""
    now = settings.now()
    for _attempt in range(5):
        with engine.begin() as conn:
            rider = _rider(conn, rider_id, lock=True)
            _check_capacity(conn, rider)
            candidate = conn.execute(
                select(jobs.c.id)
                .join(slots, slots.c.id == jobs.c.slot_id)
                .where(
                    and_(jobs.c.status == "booked", slots.c.ends_at > now, _eligible(rider.bike))
                )
                .order_by(slots.c.starts_at, SPEED_ORDER, jobs.c.id)
                .limit(1)
                .with_for_update(skip_locked=True, of=jobs)
            ).scalar()
            if candidate is None:
                return None
            if _claim_row(conn, settings, rider_id, candidate):
                code = conn.execute(select(jobs.c.code).where(jobs.c.id == candidate)).scalar()
                break
    else:  # pragma: no cover - only under extreme contention on SQLite
        raise Conflict("the board is very busy; try again")
    return _summary_by_code(engine, code)


def claim(engine: Engine, settings: Settings, rider_id: int, raw_code: str) -> dict[str, Any]:
    """Claims one specific job from the board."""
    with engine.begin() as conn:
        rider = _rider(conn, rider_id, lock=True)
        row = _job_by_code(conn, raw_code)
        if row.bike == "trike" and rider.bike != "trike":
            raise Forbidden("this load needs a cargo trike")
        _check_capacity(conn, rider)
        if not _claim_row(conn, settings, rider_id, row.id):
            raise Conflict("another rider claimed this job first")
    return _summary_by_code(engine, row.code)


def advance(
    engine: Engine, settings: Settings, rider_id: int, raw_code: str, to: str
) -> dict[str, Any]:
    if to not in TRANSITIONS:
        raise Conflict(f"cannot move a job to '{to}'")
    now = settings.now()
    with engine.begin() as conn:
        row = _job_by_code(conn, raw_code)
        values: dict[str, Any] = {
            "status": to,
            "updated_at": now,
            "version": jobs.c.version + 1,
        }
        if to == "delivered":
            values["delivered_at"] = now
        if to == "booked":
            values["rider_id"] = None
        result = conn.execute(
            update(jobs)
            .where(
                and_(
                    jobs.c.id == row.id,
                    jobs.c.rider_id == rider_id,
                    or_(*[jobs.c.status == s for s in TRANSITIONS[to]]),
                )
            )
            .values(**values)
        )
        if result.rowcount != 1:
            if row.rider_id != rider_id:
                raise Forbidden("this job belongs to another rider")
            raise Conflict(f"a {row.status.replace('_', ' ')} job cannot be marked {to}")
        note = "handed back to the board" if to == "booked" else ""
        conn.execute(
            job_events.insert().values(
                job_id=row.id, status=to, rider_id=rider_id, at=now, note=note
            )
        )
    return _summary_by_code(engine, row.code)


def _job_by_code(conn: Connection, raw_code: str) -> Any:
    code = normalise_tracking_code(raw_code)
    row = conn.execute(select(jobs).where(jobs.c.code == code)).first() if code else None
    if row is None:
        raise NotFound("no job has that code")
    return row


def _summary_by_code(engine: Engine, code: str) -> dict[str, Any]:
    with engine.connect() as conn:
        row = conn.execute(
            select(jobs, slots.c.starts_at, slots.c.ends_at)
            .join(slots, slots.c.id == jobs.c.slot_id)
            .where(jobs.c.code == code)
        ).one()
    return _job_summary(row)

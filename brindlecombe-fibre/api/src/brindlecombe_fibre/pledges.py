"""Pledging and withdrawing, with idempotency and the exactly-once build trigger.

Everything for one pledge happens in one transaction:

1. insert the pledge (the unique index rejects a second active pledge for the premise);
2. bump the area's running totals with ``UPDATE ... SET n = n + 1`` (no read-then-write);
3. lock and re-read the area row, evaluate both thresholds;
4. if the area has just crossed them: book the earliest build month with spare crew
   capacity (``UPDATE ... WHERE booked < capacity``) and flip the area to confirmed with
   ``UPDATE ... WHERE status = 'gathering'``, so only one request can ever trigger it;
5. store the response under the idempotency key, so a retried request is replayed.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select, update
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import IntegrityError

from . import domain
from .config import Settings
from .db import area_events, areas, build_months, idempotency_keys, pledges, premises
from .errors import (
    AlreadyPledged,
    Conflict,
    IdempotencyMismatch,
    InvalidRequest,
    NotFound,
    Unauthorised,
)
from .security import check_withdraw_code, new_code, new_reference, withdraw_hash

log = logging.getLogger("brindlecombe.pledges")
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@dataclass(frozen=True)
class PledgeRequest:
    premise_id: int
    plan_code: str
    name: str
    email: str
    consent: bool

    def fingerprint(self) -> str:
        body = json.dumps(
            [self.premise_id, self.plan_code, self.name.strip(), self.email.strip().lower()]
        )
        return hashlib.sha256(body.encode()).hexdigest()


def validate(req: PledgeRequest) -> None:
    problems = []
    if not req.consent:
        problems.append("Tick the box to agree to be contacted about the build.")
    if not 2 <= len(req.name.strip()) <= 80:
        problems.append("Enter your name (2 to 80 characters).")
    if not EMAIL.match(req.email.strip()) or len(req.email) > 254:
        problems.append("Enter an email address like name@example.org.")
    if req.plan_code not in domain.PLANS_BY_CODE:
        problems.append("Choose one of the plans.")
    if problems:
        raise InvalidRequest(" ".join(problems))


def next_month(day: date) -> str:
    year, month = (day.year + 1, 1) if day.month == 12 else (day.year, day.month + 1)
    return f"{year:04d}-{month:02d}"


def area_case(row) -> domain.BuildCase:
    return domain.build_case(
        premises=row.premises_count,
        pledged=row.pledged_count,
        monthly_pence=row.pledged_monthly_pence,
        vouchers_pence=row.voucher_pence,
        build_cost_pence=row.build_cost_pence,
    )


def _book_month(conn: Connection, today: date) -> str | None:
    """Takes one crew slot in the earliest month (after this one) that has room."""
    first = next_month(today)
    months = (
        conn.execute(
            select(build_months.c.month)
            .where(build_months.c.month >= first, build_months.c.booked < build_months.c.capacity)
            .order_by(build_months.c.month)
        )
        .scalars()
        .all()
    )
    for month in months:
        taken = conn.execute(
            update(build_months)
            .where(build_months.c.month == month, build_months.c.booked < build_months.c.capacity)
            .values(booked=build_months.c.booked + 1)
        )
        if taken.rowcount == 1:
            return month
    return None


def maybe_confirm(conn: Connection, area_id: int, today: date) -> dict | None:
    """Confirms the area if it has just met both thresholds. Returns the event, or None."""
    row = conn.execute(select(areas).where(areas.c.id == area_id).with_for_update()).one()
    if row.status != domain.AreaStatus.GATHERING or not area_case(row).go:
        return None
    month = _book_month(conn, today)
    flipped = conn.execute(
        update(areas)
        .where(areas.c.id == area_id, areas.c.status == domain.AreaStatus.GATHERING)
        .values(status=domain.AreaStatus.CONFIRMED, confirmed_on=today, build_month=month)
    )
    if flipped.rowcount != 1:  # pragma: no cover - guarded by the row lock above
        return None
    detail = f"{row.name} met both thresholds; build booked for {month or 'the next free month'}"
    conn.execute(
        area_events.insert().values(area_id=area_id, kind="confirmed", on_date=today, detail=detail)
    )
    log.info("area confirmed", extra={"area": row.code, "build_month": month})
    return {"area": row.code, "build_month": month, "detail": detail}


def _premise(conn: Connection, premise_id: int):
    row = conn.execute(
        select(premises, areas.c.code, areas.c.status, areas.c.name.label("area_name"))
        .join(areas, areas.c.id == premises.c.area_id)
        .where(premises.c.id == premise_id)
    ).one_or_none()
    if row is None:
        raise NotFound("We could not find that address. Search for it again by postcode.")
    return row


def create_pledge(
    engine: Engine, settings: Settings, req: PledgeRequest, idempotency_key: str | None = None
) -> tuple[int, dict]:
    """Returns (HTTP status, response body). Replays the stored response for a retried key."""
    validate(req)
    if idempotency_key is not None and not 8 <= len(idempotency_key) <= 64:
        raise InvalidRequest("Idempotency-Key must be 8 to 64 characters.")
    fingerprint = req.fingerprint()
    if idempotency_key:
        replay = _replay(engine, idempotency_key, fingerprint)
        if replay is not None:
            return replay

    today = settings.clock()
    plan = domain.PLANS_BY_CODE[req.plan_code]
    reference = new_reference(settings.code_rng)
    code = new_code(6, settings.code_rng)
    try:
        with engine.begin() as conn:
            prem = _premise(conn, req.premise_id)
            kind = domain.PremiseKind(prem.kind)
            if not domain.plan_allowed(plan, kind):
                raise InvalidRequest(f"{plan.name} is for business premises only.")
            if prem.status == domain.AreaStatus.LIVE:
                raise Conflict(
                    f"{prem.area_name} is already connected: you can order a service directly."
                )
            voucher = domain.voucher_pence(kind, bool(prem.rural))
            conn.execute(
                pledges.insert().values(
                    id=reference,
                    premise_id=prem.id,
                    active_premise_id=prem.id,
                    area_id=prem.area_id,
                    plan_code=plan.code,
                    monthly_pence=plan.monthly_pence,
                    voucher_pence=voucher,
                    name=req.name.strip(),
                    email=req.email.strip().lower(),
                    pledged_on=today,
                    withdraw_hash=withdraw_hash(settings.secret, reference, code),
                )
            )
            conn.execute(
                update(areas)
                .where(areas.c.id == prem.area_id)
                .values(
                    pledged_count=areas.c.pledged_count + 1,
                    pledged_monthly_pence=areas.c.pledged_monthly_pence + plan.monthly_pence,
                    voucher_pence=areas.c.voucher_pence + voucher,
                )
            )
            event = maybe_confirm(conn, prem.area_id, today)
            area_row = conn.execute(select(areas).where(areas.c.id == prem.area_id)).one()
            body = {
                "reference": reference,
                "withdraw_code": code,
                "plan": plan.code,
                "monthly_pence": plan.monthly_pence,
                "voucher_pence": voucher,
                "area": area_payload(area_row),
                "triggered_build": event,
            }
            if idempotency_key:
                conn.execute(
                    idempotency_keys.insert().values(
                        key=idempotency_key,
                        request_hash=fingerprint,
                        status_code=201,
                        response=json.dumps(body),
                        created_on=today,
                    )
                )
    except IntegrityError as exc:
        # Either the premise already has an active pledge, or a concurrent retry with the
        # same idempotency key committed first. Tell them apart by looking at the key.
        if idempotency_key:
            replay = _replay(engine, idempotency_key, fingerprint)
            if replay is not None:
                return replay
        raise AlreadyPledged(
            "Someone at this address has already pledged. One pledge per address is enough."
        ) from exc
    log.info("pledge created", extra={"reference": reference, "area": body["area"]["code"]})
    return 201, body


def _replay(engine: Engine, key: str, fingerprint: str) -> tuple[int, dict] | None:
    with engine.connect() as conn:
        row = conn.execute(
            select(idempotency_keys).where(idempotency_keys.c.key == key)
        ).one_or_none()
    if row is None:
        return None
    if row.request_hash != fingerprint:
        raise IdempotencyMismatch("That Idempotency-Key was already used for a different pledge.")
    return row.status_code, json.loads(row.response)


def withdraw_pledge(engine: Engine, settings: Settings, reference: str, code: str) -> dict:
    today = settings.clock()
    with engine.begin() as conn:
        row = conn.execute(
            select(pledges).where(pledges.c.id == reference.strip().upper())
        ).one_or_none()
        if row is None:
            raise NotFound("We could not find a pledge with that reference.")
        if not check_withdraw_code(settings.secret, row.id, code, row.withdraw_hash):
            raise Unauthorised("That withdraw code does not match the pledge.")
        done = conn.execute(
            update(pledges)
            .where(pledges.c.id == row.id, pledges.c.withdrawn_on.is_(None))
            .values(withdrawn_on=today, active_premise_id=None)
        )
        if done.rowcount != 1:
            raise Conflict("This pledge has already been withdrawn.")
        conn.execute(
            update(areas)
            .where(areas.c.id == row.area_id)
            .values(
                pledged_count=areas.c.pledged_count - 1,
                pledged_monthly_pence=areas.c.pledged_monthly_pence - row.monthly_pence,
                voucher_pence=areas.c.voucher_pence - row.voucher_pence,
            )
        )
        area_row = conn.execute(select(areas).where(areas.c.id == row.area_id)).one()
    # A confirmed area stays confirmed: crews and wayleaves are already booked.
    return {"reference": row.id, "withdrawn_on": today.isoformat(), "area": area_payload(area_row)}


def area_payload(row) -> dict:
    case = area_case(row)
    return {
        "code": row.code,
        "name": row.name,
        "blurb": row.blurb,
        "rural": bool(row.rural),
        "shape": row.shape,
        "label": [row.label_x, row.label_y],
        "status": row.status,
        "build_month": row.build_month,
        "confirmed_on": row.confirmed_on.isoformat() if row.confirmed_on else None,
        "premises": case.premises,
        "pledged": case.pledged,
        "take_up": case.take_up,
        "pledged_value_pence": case.pledged_value_pence,
        "build_cost_pence": case.build_cost_pence,
        "funding": case.funding,
        "take_up_met": case.take_up_met,
        "funding_met": case.funding_met,
        "pledges_still_needed": case.pledges_still_needed,
        "value_still_needed_pence": case.value_still_needed_pence,
    }

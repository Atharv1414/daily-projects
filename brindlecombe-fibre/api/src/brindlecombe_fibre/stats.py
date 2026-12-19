"""Read models: address lookup, area pages, league table, timeline and reconciliation.

The analytical queries use window functions (RANK, running SUM ... OVER) written in SQL that
both MySQL 8 and SQLite 3.25+ understand, so the same code is tested on both engines.
"""

from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.engine import Engine

from . import domain
from .db import areas, build_months, pledges, premises, streets
from .errors import InvalidRequest, NotFound
from .pledges import area_payload

POSTCODE = re.compile(r"^([A-Z]{1,2}\d[A-Z\d]?)\s*(\d[A-Z]{2})$")


def normalise_postcode(raw: str) -> str:
    match = POSTCODE.match(raw.strip().upper())
    if not match:
        raise InvalidRequest("Enter a full postcode, like BC2 4TL.")
    return f"{match.group(1)} {match.group(2)}"


def all_areas(engine: Engine) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(select(areas).order_by(areas.c.id)).all()
    return [area_payload(r) for r in rows]


def town_summary(engine: Engine) -> dict:
    data = all_areas(engine)
    return {
        "premises": sum(a["premises"] for a in data),
        "pledged": sum(a["pledged"] for a in data),
        "areas": len(data),
        "confirmed": sum(a["status"] == "confirmed" for a in data),
        "live": sum(a["status"] == "live" for a in data),
        "areas_detail": data,
    }


STREET_PROGRESS = text(
    """
    select s.id, s.name, s.postcode, s.path,
           count(p.id) as premises,
           count(pl.id) as pledged,
           rank() over (order by count(pl.id) * 1.0 / count(p.id) desc) as street_rank
    from streets s
    join premises p on p.street_id = s.id
    left join pledges pl on pl.active_premise_id = p.id
    where s.area_id = :area_id
    group by s.id, s.name, s.postcode, s.path
    order by street_rank, s.name
    """
)


def area_detail(engine: Engine, code: str) -> dict:
    with engine.connect() as conn:
        row = conn.execute(select(areas).where(areas.c.code == code.upper())).one_or_none()
        if row is None:
            raise NotFound(f"There is no build area called {code}.")
        street_rows = conn.execute(STREET_PROGRESS, {"area_id": row.id}).all()
    body = area_payload(row)
    body["streets"] = [
        {
            "id": s.id,
            "name": s.name,
            "postcode": s.postcode,
            "path": s.path,
            "premises": s.premises,
            "pledged": s.pledged,
            "take_up": round(s.pledged / s.premises, 4),
            "rank": s.street_rank,
        }
        for s in street_rows
    ]
    return body


def lookup_postcode(engine: Engine, raw: str) -> dict:
    postcode = normalise_postcode(raw)
    with engine.connect() as conn:
        rows = conn.execute(
            select(
                premises.c.id,
                premises.c.label,
                premises.c.kind,
                premises.c.rural,
                premises.c.sort_key,
                streets.c.name.label("street"),
                areas.c.code.label("area"),
                areas.c.status.label("area_status"),
                pledges.c.id.label("pledge"),
            )
            .join(streets, streets.c.id == premises.c.street_id)
            .join(areas, areas.c.id == premises.c.area_id)
            .outerjoin(pledges, pledges.c.active_premise_id == premises.c.id)
            .where(streets.c.postcode == postcode)
            .order_by(streets.c.name, premises.c.sort_key)
        ).all()
    if not rows:
        raise NotFound(
            f"{postcode} is not in the Brindlecombe build plan. Check it, or try a street name."
        )
    out = []
    for r in rows:
        kind = domain.PremiseKind(r.kind)
        out.append(
            {
                "id": r.id,
                "address": f"{r.label} {r.street}" if r.label[:1].isdigit() else r.label,
                "street": r.street,
                "kind": kind.value,
                "area": r.area,
                "area_status": r.area_status,
                "pledged": r.pledge is not None,
                "voucher_pence": domain.voucher_pence(kind, bool(r.rural)),
                "plans": [p.code for p in domain.PLANS if domain.plan_allowed(p, kind)],
            }
        )
    return {"postcode": postcode, "premises": out}


def search_streets(engine: Engine, q: str) -> list[dict]:
    q = q.strip()
    if len(q) < 3:
        raise InvalidRequest("Type at least three letters of the street name.")
    escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    with engine.connect() as conn:
        rows = conn.execute(
            select(streets.c.name, streets.c.postcode, areas.c.code)
            .join(areas, areas.c.id == streets.c.area_id)
            .where(streets.c.name.ilike(f"%{escaped}%", escape="\\"))
            .order_by(streets.c.name)
            .limit(10)
        ).all()
    return [{"street": r.name, "postcode": r.postcode, "area": r.code} for r in rows]


LEAGUE = text(
    """
    select code, name, status, premises_count, pledged_count,
           rank() over (order by pledged_count * 1.0 / premises_count desc) as take_up_rank,
           rank() over (order by pledged_count desc) as pledges_rank
    from areas
    order by take_up_rank, code
    """
)


def league(engine: Engine) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(LEAGUE).all()
    return [
        {
            "code": r.code,
            "name": r.name,
            "status": r.status,
            "premises": r.premises_count,
            "pledged": r.pledged_count,
            "take_up": round(r.pledged_count / r.premises_count, 4),
            "rank": r.take_up_rank,
            "pledges_rank": r.pledges_rank,
        }
        for r in rows
    ]


TIMELINE = text(
    """
    select a.code, d.pledged_on, d.n,
           sum(d.n) over (partition by d.area_id order by d.pledged_on
                          rows between unbounded preceding and current row) as running
    from (
        select area_id, pledged_on, count(*) as n
        from pledges
        where withdrawn_on is null
        group by area_id, pledged_on
    ) d
    join areas a on a.id = d.area_id
    order by a.code, d.pledged_on
    """
)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


def timeline(engine: Engine) -> dict:
    """Weekly running totals per area (active pledges), for the progress chart."""
    with engine.connect() as conn:
        rows = conn.execute(TIMELINE).all()
    series: dict[str, dict[str, int]] = {}
    for r in rows:
        day = r.pledged_on if isinstance(r.pledged_on, date) else date.fromisoformat(r.pledged_on)
        week = week_start(day).isoformat()
        series.setdefault(r.code, {})[week] = int(r.running)  # last day of the week wins
    weeks = sorted({w for s in series.values() for w in s})
    out = {}
    for code, points in series.items():
        running, filled = 0, []
        for w in weeks:
            running = points.get(w, running)
            filled.append(running)
        out[code] = filled
    return {"weeks": weeks, "series": out}


def build_schedule(engine: Engine) -> list[dict]:
    with engine.connect() as conn:
        months = conn.execute(select(build_months).order_by(build_months.c.month)).all()
        booked = conn.execute(
            select(areas.c.code, areas.c.name, areas.c.build_month).where(
                areas.c.build_month.is_not(None)
            )
        ).all()
    by_month: dict[str, list[dict]] = {}
    for b in booked:
        by_month.setdefault(b.build_month, []).append({"code": b.code, "name": b.name})
    return [
        {
            "month": m.month,
            "capacity": m.capacity,
            "booked": m.booked,
            "areas": sorted(by_month.get(m.month, []), key=lambda a: a["code"]),
        }
        for m in months
    ]


def staff_pledges(engine: Engine, area: str | None, status: str, page: int, page_size: int) -> dict:
    if status not in {"active", "withdrawn", "all"}:
        raise InvalidRequest("status must be active, withdrawn or all.")
    if page < 1 or not 1 <= page_size <= 100:
        raise InvalidRequest("page starts at 1 and page_size is 1 to 100.")
    query = select(
        pledges.c.id,
        pledges.c.plan_code,
        pledges.c.name,
        pledges.c.email,
        pledges.c.pledged_on,
        pledges.c.withdrawn_on,
        areas.c.code.label("area"),
    ).join(areas, areas.c.id == pledges.c.area_id)
    if area:
        query = query.where(areas.c.code == area.upper())
    if status == "active":
        query = query.where(pledges.c.withdrawn_on.is_(None))
    elif status == "withdrawn":
        query = query.where(pledges.c.withdrawn_on.is_not(None))
    with engine.connect() as conn:
        total = conn.execute(select(func.count()).select_from(query.subquery())).scalar_one()
        rows = conn.execute(
            query.order_by(pledges.c.pledged_on.desc(), pledges.c.id)
            .limit(page_size)
            .offset((page - 1) * page_size)
        ).all()
    return {
        "page": page,
        "page_size": page_size,
        "total": total,
        "items": [
            {
                "reference": r.id,
                "area": r.area,
                "plan": r.plan_code,
                "name": r.name,
                "email": domain.mask_email(r.email),
                "pledged_on": r.pledged_on.isoformat(),
                "withdrawn_on": r.withdrawn_on.isoformat() if r.withdrawn_on else None,
            }
            for r in rows
        ],
    }


RECONCILE = text(
    """
    select a.code, a.pledged_count, a.pledged_monthly_pence, a.voucher_pence,
           count(pl.id) as actual_count,
           coalesce(sum(pl.monthly_pence), 0) as actual_monthly,
           coalesce(sum(pl.voucher_pence), 0) as actual_vouchers
    from areas a
    left join pledges pl on pl.area_id = a.id and pl.withdrawn_on is null
    group by a.code, a.pledged_count, a.pledged_monthly_pence, a.voucher_pence
    order by a.code
    """
)


def reconcile(engine: Engine) -> dict:
    """Running totals on areas must equal a fresh aggregate of the pledges table."""
    with engine.connect() as conn:
        rows = conn.execute(RECONCILE).all()
    mismatches = [
        r.code
        for r in rows
        if (r.pledged_count, r.pledged_monthly_pence, r.voucher_pence)
        != (r.actual_count, int(r.actual_monthly), int(r.actual_vouchers))
    ]
    return {"areas_checked": len(rows), "mismatches": mismatches, "ok": not mismatches}

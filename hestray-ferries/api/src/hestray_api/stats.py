"""Questions about many sailings at once, answered in SQL that MySQL and SQLite both accept."""

from __future__ import annotations

from datetime import date
from typing import Any

from sqlalchemy import Date, bindparam, text
from sqlalchemy.engine import Connection

from . import ship

# One row for each sailing and leg, even with nobody booked. A through booking counts on both legs.
_LEGS = f"""
with legs as (select 0 as leg union all select 1),
loads as (
    select s.id, s.sail_date, l.leg,
           coalesce(sum(b.passengers), 0) as people,
           coalesce(sum(b.length_cm + {ship.GAP}), 0) as used_cm
    from sailings s
    cross join legs l
    left join bookings b
        on b.sailing_id = s.id and b.status = 'confirmed'
       and b.board <= l.leg and l.leg < b.alight
    where s.sail_date between :first and :last
    group by s.id, s.sail_date, l.leg
)
"""

_BUSY = (
    _LEGS
    + """,
fullest as (  -- a ferry is as full as its fullest leg
    select sail_date, used_cm,
           row_number() over (partition by id order by used_cm desc, leg) as place
    from loads
)
select sail_date, count(*) as sailings, avg(used_cm) as used_cm, max(used_cm) as most_cm,
       rank() over (order by avg(used_cm) desc) as busiest
from fullest where place = 1
group by sail_date order by sail_date
"""
)


def _dated(sql: str) -> Any:
    return text(sql).bindparams(bindparam("first", type_=Date), bindparam("last", type_=Date))


def busy_days(conn: Connection, first: date, last: date) -> list[dict[str, Any]]:
    """How full the deck is on each day, and which days are worst."""
    deck = sum(lane.length for lane in ship.LANES)
    rows = conn.execute(_dated(_BUSY), {"first": first, "last": last}).mappings()
    return [
        {
            "date": str(r["sail_date"])[:10],
            "sailings": int(r["sailings"]),
            "deck_percent": round(100 * float(r["used_cm"]) / deck),
            "fullest_percent": round(100 * float(r["most_cm"]) / deck),
            "busiest": int(r["busiest"]),
        }
        for r in rows
    ]

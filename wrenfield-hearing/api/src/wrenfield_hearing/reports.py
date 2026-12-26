"""How well the clinic's time is used. The work is done in SQL, on MySQL and SQLite alike."""

from __future__ import annotations

from datetime import date

from sqlalchemy import text
from sqlalchemy.engine import Engine

# Visits per resource and day, with the idle time before the next one.
_GAPS = text("""
WITH spans AS (
    SELECT c.resource, c.day, c.visit_id,
           MIN(c.quarter) AS starts, MAX(c.quarter) + 1 AS ends
    FROM claims c JOIN visits v ON v.id = c.visit_id
    WHERE v.status = 'booked' AND c.day BETWEEN :first AND :last
    GROUP BY c.resource, c.day, c.visit_id
),
neighbours AS (
    SELECT resource, day, starts, ends,
           LEAD(starts) OVER (PARTITION BY resource, day ORDER BY starts) AS next_starts
    FROM spans
)
SELECT resource, COUNT(*) AS visits, SUM(ends - starts) AS quarters,
       SUM(CASE WHEN next_starts - ends = 1 THEN 1 ELSE 0 END) AS stranded
FROM neighbours GROUP BY resource ORDER BY resource
""")

# Each day's bookings beside the average of the seven working days up to it.
_TREND = text("""
WITH per_day AS (
    SELECT day, COUNT(*) AS visits FROM visits
    WHERE status = 'booked' AND day BETWEEN :first AND :last GROUP BY day
)
SELECT day, visits,
       AVG(visits) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling
FROM per_day ORDER BY day
""")


def usage(engine: Engine, first: date, last: date) -> list[dict]:
    """Per clinician and room: visits, quarters used, and gaps too short to book (15 minutes)."""
    with engine.connect() as conn:
        rows = conn.execute(_GAPS, {"first": first, "last": last}).mappings()
        return [{k: (v if k == "resource" else int(v)) for k, v in r.items()} for r in rows]


def trend(engine: Engine, first: date, last: date) -> list[dict]:
    with engine.connect() as conn:
        rows = conn.execute(_TREND, {"first": first, "last": last}).mappings()
        return [
            {
                "day": str(r["day"]),
                "visits": int(r["visits"]),
                "rolling": round(float(r["rolling"]), 2),
            }
            for r in rows
        ]

"""Co-op figures for the public stats page, in SQL that runs on MySQL 8 and SQLite 3.25+.

Window functions do the work: RANK() for the weekly table, a seven-day moving average and a
running total for the daily series, and LAG() for the time between one rider's drops.
tests/test_stats.py recomputes each figure in plain Python and compares.
"""

from __future__ import annotations

import statistics
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from .config import Settings

LEADERBOARD = text(
    """
    WITH weekly AS (
        SELECT r.id, r.name, r.bike,
               COUNT(j.id) AS deliveries,
               COALESCE(SUM(j.rider_pay_pence), 0) AS pay_pence,
               COALESCE(SUM(j.climb_m), 0) AS climb_m
        FROM riders r
        LEFT JOIN jobs j
               ON j.rider_id = r.id AND j.status = 'delivered'
              AND j.delivered_at >= :since AND j.delivered_at < :until
        WHERE r.active = 1
        GROUP BY r.id, r.name, r.bike
    )
    SELECT id, name, bike, deliveries, pay_pence, climb_m,
           RANK() OVER (ORDER BY deliveries DESC) AS position,
           SUM(climb_m) OVER () AS team_climb_m
    FROM weekly
    ORDER BY position, name
    """
)

DAILY = text(
    """
    WITH daily AS (
        SELECT DATE(j.delivered_at) AS day,
               COUNT(*) AS deliveries,
               SUM(j.distance_m) AS distance_m,
               SUM(j.co2e_g) AS co2e_g,
               SUM(CASE WHEN j.delivered_at <= s.ends_at THEN 1 ELSE 0 END) AS on_time
        FROM jobs j
        JOIN slots s ON s.id = j.slot_id
        WHERE j.status = 'delivered' AND j.delivered_at >= :since AND j.delivered_at < :until
        GROUP BY DATE(j.delivered_at)
    )
    SELECT day, deliveries, distance_m, co2e_g, on_time,
           AVG(deliveries) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)
               AS deliveries_avg7,
           SUM(co2e_g) OVER (ORDER BY day ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               AS co2e_running_g
    FROM daily
    ORDER BY day
    """
)

GAPS = text(
    """
    SELECT rider_id, delivered_at,
           LAG(delivered_at) OVER (
               PARTITION BY rider_id, DATE(delivered_at) ORDER BY delivered_at
           ) AS previous_at
    FROM jobs
    WHERE status = 'delivered' AND delivered_at >= :since AND delivered_at < :until
    """
)

TOTALS = text(
    """
    SELECT COUNT(*) AS deliveries,
           COALESCE(SUM(distance_m), 0) AS distance_m,
           COALESCE(SUM(climb_m), 0) AS climb_m,
           COALESCE(SUM(co2e_g), 0) AS co2e_g,
           COALESCE(SUM(rider_pay_pence), 0) AS rider_pay_pence,
           COALESCE(SUM(subtotal_pence), 0) AS revenue_pence
    FROM jobs WHERE status = 'delivered'
    """
)


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))  # SQLite returns DATE() as text


def _as_datetime(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def co_op_stats(engine: Engine, settings: Settings, days: int = 28) -> dict[str, Any]:
    now = settings.now()
    until = datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
    week_since = until - timedelta(days=7)
    since = until - timedelta(days=days)
    with engine.connect() as conn:
        board = conn.execute(LEADERBOARD, {"since": week_since, "until": until}).mappings().all()
        daily = conn.execute(DAILY, {"since": since, "until": until}).mappings().all()
        gaps = conn.execute(GAPS, {"since": week_since, "until": until}).mappings().all()
        totals = conn.execute(TOTALS).mappings().one()

    minutes = [
        (_as_datetime(g["delivered_at"]) - _as_datetime(g["previous_at"])).total_seconds() / 60
        for g in gaps
        if g["previous_at"] is not None
    ]
    delivered = sum(int(d["deliveries"]) for d in daily)
    on_time = sum(int(d["on_time"]) for d in daily)
    return {
        "as_of": now.isoformat(timespec="minutes"),
        "totals": {k: int(v) for k, v in totals.items()},
        "on_time_rate": round(on_time / delivered, 4) if delivered else None,
        "median_minutes_between_drops": round(statistics.median(minutes), 1) if minutes else None,
        "leaderboard": [
            {
                "position": int(r["position"]),
                "name": r["name"],
                "bike": r["bike"],
                "deliveries": int(r["deliveries"]),
                "pay_pence": int(r["pay_pence"]),
                "climb_m": int(r["climb_m"]),
            }
            for r in board
        ],
        "team_climb_m": int(board[0]["team_climb_m"]) if board else 0,
        "daily": [
            {
                "day": _as_date(d["day"]).isoformat(),
                "deliveries": int(d["deliveries"]),
                "distance_m": int(d["distance_m"]),
                "co2e_g": int(d["co2e_g"]),
                "on_time": int(d["on_time"]),
                "deliveries_avg7": round(float(d["deliveries_avg7"]), 2),
                "co2e_running_g": int(d["co2e_running_g"]),
            }
            for d in daily
        ],
    }

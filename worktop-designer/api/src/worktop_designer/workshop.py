"""Workshop capacity: weeks on offer, lead time and a utilisation report."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.engine import Engine

from .config import Settings
from .db import workshop_weeks


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def earliest_week(settings: Settings, today: date) -> date:
    """Timber needs acclimatising and blanks need ordering: nothing before this Monday."""
    return monday(today) + timedelta(weeks=settings.lead_weeks + 1)


def ensure_weeks(engine: Engine, settings: Settings, first: date, count: int) -> int:
    """Creates any missing weeks with the standard capacity. Idempotent."""
    created = 0
    with engine.begin() as conn:
        have = set(conn.scalars(select(workshop_weeks.c.week_start)))
        for i in range(count):
            week = monday(first) + timedelta(weeks=i)
            if week not in have:
                conn.execute(
                    workshop_weeks.insert().values(
                        week_start=week,
                        capacity_tenths=settings.weekly_capacity_tenths,
                        booked_tenths=0,
                    )
                )
                created += 1
    return created


# Window functions run the same on MySQL 8 and SQLite 3.25+.
REPORT_SQL = text(
    """
    SELECT week_start,
           capacity_tenths,
           booked_tenths,
           capacity_tenths - booked_tenths AS free_tenths,
           SUM(booked_tenths) OVER (ORDER BY week_start
                                    ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
               AS cumulative_booked_tenths,
           AVG(booked_tenths) OVER (ORDER BY week_start
                                    ROWS BETWEEN 3 PRECEDING AND CURRENT ROW)
               AS rolling_avg_booked_tenths
    FROM workshop_weeks
    WHERE week_start >= :first
    ORDER BY week_start
    LIMIT :count
    """
)


def weeks_report(
    engine: Engine, settings: Settings, today: date, count: int = 12, hours_tenths: int = 0
) -> dict[str, Any]:
    first_offered = earliest_week(settings, today)
    with engine.connect() as conn:
        rows = conn.execute(REPORT_SQL, {"first": monday(today), "count": count}).mappings().all()
    weeks = []
    for r in rows:
        week = r["week_start"]
        if isinstance(week, str):  # SQLite text-mode dates
            week = date.fromisoformat(week)
        free = int(r["free_tenths"])
        weeks.append(
            {
                "week_start": week.isoformat(),
                "capacity_tenths": int(r["capacity_tenths"]),
                "booked_tenths": int(r["booked_tenths"]),
                "free_tenths": free,
                "utilisation_permille": int(r["booked_tenths"]) * 1000 // int(r["capacity_tenths"]),
                "cumulative_booked_tenths": int(r["cumulative_booked_tenths"]),
                "rolling_avg_booked_tenths": round(float(r["rolling_avg_booked_tenths"])),
                "offered": week >= first_offered,
                "fits": week >= first_offered and free >= hours_tenths,
            }
        )
    first_fit = next((w["week_start"] for w in weeks if w["fits"]), None)
    return {
        "today": today.isoformat(),
        "earliest_offered": first_offered.isoformat(),
        "hours_tenths": hours_tenths,
        "first_fit": first_fit,
        "weeks": weeks,
    }

"""Behaviour that only a real server can prove. Skipped unless DATABASE_URL is MySQL."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from worktop_designer import quotes
from worktop_designer.contract import CASES
from worktop_designer.db import workshop_weeks
from worktop_designer.design import Design

pytestmark = pytest.mark.mysql
TODAY = date(2026, 12, 7)


def test_concurrent_bookings_never_overbook_a_week(seeded, settings):
    week = date(2027, 2, 1)  # empty in the seed
    with seeded.begin() as conn:
        conn.execute(
            update(workshop_weeks)
            .where(workshop_weeks.c.week_start == week)
            .values(capacity_tenths=500, booked_tenths=0)
        )
    design = Design.model_validate(CASES[2][1])  # L-shape with an inset sink
    refs = [
        quotes.create_quote(seeded, design, f"C{i}", f"c{i}@example.com")["ref"] for i in range(8)
    ]
    hours = quotes.get_quote(seeded, refs[0])["price"]["workshop_hours_tenths"]

    def book(ref):
        try:
            quotes.book_week(seeded, settings, ref, week, f"key-{ref}", TODAY)
            return "ok"
        except Exception as exc:  # noqa: BLE001 - we count outcomes
            return type(exc).__name__

    with ThreadPoolExecutor(8) as pool:
        outcomes = list(pool.map(book, refs))
    assert outcomes.count("ok") == 500 // hours
    assert set(outcomes) <= {"ok", "WeekFull"}
    with seeded.connect() as conn:
        booked = conn.execute(
            select(workshop_weeks.c.booked_tenths).where(workshop_weeks.c.week_start == week)
        ).scalar_one()
    assert booked == outcomes.count("ok") * hours <= 500


def test_concurrent_revisions_only_one_wins(client):
    design = CASES[2][1]
    ref = client.post(
        "/api/quotes", json={"design": design, "customer": {"name": "A", "email": "a@example.com"}}
    ).json()["ref"]

    def attempt(i):
        runs = [{"length": 3200 + i, "depth": 620}, {"length": 2100, "depth": 620}]
        return client.put(
            f"/api/quotes/{ref}",
            json={"design": {**design, "runs": runs}},
            headers={"If-Match": "1"},
        ).status_code

    with ThreadPoolExecutor(4) as pool:
        codes = sorted(pool.map(attempt, range(4)))
    assert codes == [200, 409, 409, 409]


def test_check_constraint_rejects_direct_overbooking(seeded):
    with pytest.raises(DBAPIError), seeded.begin() as conn:
        conn.execute(text("UPDATE workshop_weeks SET booked_tenths = capacity_tenths + 1"))


DRAFT_LIST = (
    "EXPLAIN SELECT ref FROM quotes WHERE status = 'draft' ORDER BY updated_at DESC LIMIT 20"
)
BY_REF = "EXPLAIN SELECT * FROM quotes WHERE ref = 'AJ-K7TCH3'"


def explain(engine, sql):
    with engine.connect() as conn:
        return conn.execute(text(sql)).mappings().all()


def test_quote_lookup_uses_the_unique_index(seeded):
    plan = explain(seeded, BY_REF)
    assert plan[0]["key"] == "uq_quotes_ref"
    assert plan[0]["type"] == "const"


def test_draft_list_uses_the_migration_2_index(seeded):
    plan = explain(seeded, DRAFT_LIST)
    assert plan[0]["key"] == "ix_quotes_status_updated"

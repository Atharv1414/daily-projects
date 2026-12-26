"""What only a real server can prove. Skipped unless DATABASE_URL points at MySQL."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from wrenfield_hearing.booking import Slot
from wrenfield_hearing.db import claims, visits
from wrenfield_hearing.errors import ClinicError
from wrenfield_hearing.seed import seed

from .conftest import PERSON

pytestmark = pytest.mark.mysql
MONDAY = date(2027, 1, 11)


def race(jobs):
    def run(job):
        try:
            return job()
        except ClinicError as error:
            return error.code

    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


def test_sixteen_people_one_time_one_visit(desk, engine):
    jobs = [
        lambda n=n: desk.hold("check", Slot(MONDAY, 36), f"race-{n:04d}")[0]["ref"]
        for n in range(16)
    ]
    results = race(jobs)
    assert results.count("slot_taken") == 15
    with engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(claims)) == 6
        assert conn.scalar(select(func.count()).select_from(visits)) == 1


def test_overlapping_requests_never_share_a_quarter(desk, engine):
    """Every start of the morning at once, for two services that share staff."""
    jobs = [
        lambda s=s, code=code: desk.hold(code, Slot(MONDAY, s), f"mix-{code}-{s}")[0]["ref"]
        for s in range(36, 47)
        for code in ("check", "wax")
    ]
    results = race(jobs)
    booked = [r for r in results if r.startswith("WH")]
    assert set(results) - set(booked) <= {"slot_taken"}
    assert len(booked) >= 4
    with engine.connect() as conn:
        spans = conn.execute(select(visits.c.quarters, visits.c.status)).all()
        rows = conn.scalar(select(func.count()).select_from(claims))
    assert len(spans) == len(booked)
    assert rows == 2 * sum(q for q, _ in spans)


def test_the_same_request_sent_twice_at_once_makes_one_visit(desk):
    jobs = [lambda: desk.hold("check", Slot(MONDAY, 36), "double-click")[0]["ref"]] * 6
    assert len(set(race(jobs))) == 1


def test_two_people_swapping_into_one_gap(desk):
    held = [
        desk.hold("check", Slot(MONDAY, start), f"swap-{start:04d}")[0] for start in (36, 40, 57)
    ]
    for visit in held:
        desk.confirm(visit["ref"], visit["code"], PERSON)
    jobs = [lambda v=v: desk.move(v["ref"], v["code"], Slot(MONDAY, 62))["ref"] for v in held]
    results = race(jobs)
    assert results.count("slot_taken") == 2
    starts = sorted(desk.get(v["ref"], v["code"])["start"] for v in held)
    assert len(starts) == 3
    assert 62 in starts


def test_the_database_refuses_a_double_booking_by_itself(desk, engine):
    desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    with pytest.raises(DBAPIError, match="Duplicate entry"), engine.begin() as conn:
        conn.execute(text("INSERT INTO claims SELECT resource, day, quarter, visit_id FROM claims"))


def test_the_database_refuses_a_cancelled_visit_with_a_name(desk, engine):
    held, _ = desk.hold("check", Slot(MONDAY, 36), "key-00000001")
    desk.confirm(held["ref"], held["code"], PERSON)
    with pytest.raises(DBAPIError, match="ck_visits_cancelled_forgotten"), engine.begin() as conn:
        conn.execute(text("UPDATE visits SET status = 'cancelled'"))


@pytest.mark.parametrize(
    ("query", "index"),
    [
        ("SELECT * FROM claims WHERE day = '2027-01-12'", "ix_claims_day"),
        ("SELECT id FROM visits WHERE ref = 'WHAAAAAA' OR ref = 'WHCCCCCC'", "uq_visits_ref"),
        (
            "SELECT id FROM visits WHERE status = 'held' AND hold_expires_at <= '2027-01-08 10:00'",
            "ix_visits_expiring",
        ),
    ],
)
def test_common_questions_use_an_index(desk, engine, query, index):
    seed(desk, MONDAY, days=20)
    with engine.begin() as conn:
        conn.execute(text("ANALYZE TABLE claims, visits"))
        plan = conn.execute(text(f"EXPLAIN {query}")).mappings().one()
    assert plan["key"] == index

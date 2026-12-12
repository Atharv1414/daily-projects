"""Tests that need a real MySQL server: row locks, SKIP LOCKED and index use.

Run with ./scripts/with-mysql.sh pytest -q (CI sets DATABASE_URL to MySQL 8.4).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from sqlalchemy import func, select, text

from cargo_bike_courier import dispatch, jobs
from cargo_bike_courier import slots as slot_service
from cargo_bike_courier.db import job_events, riders, slots
from cargo_bike_courier.errors import Conflict, SlotUnavailable

pytestmark = pytest.mark.mysql


def _req(slot_id, kg):
    return jobs.BookingRequest(
        pickup="market",
        dropoff="uni",
        size="parcel",
        kg=kg,
        speed="scheduled",
        slot_id=slot_id,
        sender_name="Mills Florist",
        recipient_name="Omar K.",
    )


def test_parallel_bookings_never_overbook(empty_engine, settings):
    with empty_engine.begin() as conn:
        slot_service.ensure_slots(conn, settings, date(2026, 12, 14), 1)
        slot_id = conn.execute(
            select(slots.c.id).where(slots.c.bike == "two_wheel", slots.c.start_hour == 12)
        ).scalar_one()

    def attempt(i):
        try:
            jobs.book(empty_engine, settings, _req(slot_id, 1 + i % 10), f"par-key-{i:04d}")
            return "ok"
        except SlotUnavailable:
            return "full"

    with ThreadPoolExecutor(max_workers=12) as pool:
        outcomes = list(pool.map(attempt, range(30)))
    assert outcomes.count("ok") == settings.two_wheel_capacity
    with empty_engine.connect() as conn:
        assert conn.execute(select(slots.c.booked).where(slots.c.id == slot_id)).scalar() == 6


def test_skip_locked_claims_never_hand_out_a_job_twice(seeded, settings):
    with seeded.connect() as conn:
        rider_ids = conn.execute(select(riders.c.id)).scalars().all()

    def grab(rider_id):
        got = []
        for _ in range(3):
            try:
                job = dispatch.claim_next(seeded, settings, rider_id)
            except Conflict:
                break
            if job:
                got.append(job["code"])
        return got

    with ThreadPoolExecutor(max_workers=len(rider_ids)) as pool:
        claimed = [code for batch in pool.map(grab, rider_ids) for code in batch]
    assert claimed and len(claimed) == len(set(claimed))
    with seeded.connect() as conn:
        events = conn.execute(
            select(func.count()).select_from(job_events).where(job_events.c.status == "claimed")
        ).scalar()
        active = conn.execute(
            text(
                "SELECT rider_id, COUNT(*) FROM jobs WHERE status IN ('claimed','picked_up') "
                "GROUP BY rider_id HAVING COUNT(*) > 3"
            )
        ).all()
    assert events >= len(claimed)
    assert active == []


def test_board_query_uses_the_status_index(seeded):
    with seeded.connect() as conn:
        plan = (
            conn.execute(
                text("EXPLAIN SELECT id FROM jobs WHERE status = 'booked' ORDER BY slot_id")
            )
            .mappings()
            .all()
        )
    assert any(row["key"] == "ix_jobs_status_slot" for row in plan)


def test_check_constraint_blocks_overbooking_even_without_the_app(seeded):
    with pytest.raises(Exception, match="(?i)check"), seeded.begin() as conn:
        conn.execute(text("UPDATE slots SET booked = capacity + 1 WHERE id = 1"))

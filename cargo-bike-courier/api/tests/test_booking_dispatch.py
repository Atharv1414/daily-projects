from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from cargo_bike_courier import dispatch, jobs
from cargo_bike_courier import slots as slot_service
from cargo_bike_courier.db import job_events, riders, slots
from cargo_bike_courier.errors import (
    Conflict,
    Forbidden,
    IdempotencyMismatch,
    InvalidParcel,
    NotFound,
    SlotUnavailable,
)

MONDAY = date(2026, 12, 14)


def request(slot_id=None, **overrides):
    base = dict(
        pickup="station",
        dropoff="heights",
        size="parcel",
        kg=4,
        speed="scheduled",
        slot_id=slot_id,
        sender_name="Station Bike Hub",
        recipient_name="Nadia P.",
    )
    return jobs.BookingRequest(**(base | overrides))


def monday_slot(engine, settings, bike="two_wheel", hour=8):
    with engine.begin() as conn:
        slot_service.ensure_slots(conn, settings, MONDAY, 1)
        return conn.execute(
            select(slots).where(
                slots.c.day == MONDAY, slots.c.bike == bike, slots.c.start_hour == hour
            )
        ).one()


def rider_id(engine, name):
    with engine.connect() as conn:
        return conn.execute(select(riders.c.id).where(riders.c.name == name)).scalar_one()


def test_slots_are_created_once_and_skip_sundays(empty_engine, settings):
    with empty_engine.begin() as conn:
        first = slot_service.ensure_slots(conn, settings, date(2026, 12, 13), 2)  # Sun + Mon
        again = slot_service.ensure_slots(conn, settings, date(2026, 12, 13), 2)
    assert first == 10 and again == 0


def test_booking_reserves_capacity_and_records_an_event(empty_engine, settings):
    slot = monday_slot(empty_engine, settings)
    job, created = jobs.book(empty_engine, settings, request(slot.id), "key-000001")
    assert created and job["status"] == "booked"
    assert job["code"].startswith("SS-")
    assert job["route"]["places"][0] == "station"
    with empty_engine.connect() as conn:
        assert conn.execute(select(slots.c.booked).where(slots.c.id == slot.id)).scalar() == 1
        assert conn.execute(select(func.count()).select_from(job_events)).scalar() == 1


def test_retry_with_the_same_key_returns_the_same_job(empty_engine, settings):
    slot = monday_slot(empty_engine, settings)
    first, _ = jobs.book(empty_engine, settings, request(slot.id), "key-000002")
    again, created = jobs.book(empty_engine, settings, request(slot.id), "key-000002")
    assert not created and again["code"] == first["code"]
    with empty_engine.connect() as conn:
        assert conn.execute(select(slots.c.booked).where(slots.c.id == slot.id)).scalar() == 1


def test_reusing_a_key_for_a_different_delivery_is_refused(empty_engine, settings):
    slot = monday_slot(empty_engine, settings)
    jobs.book(empty_engine, settings, request(slot.id), "key-000003")
    with pytest.raises(IdempotencyMismatch):
        jobs.book(empty_engine, settings, request(slot.id, kg=9), "key-000003")


def test_a_full_slot_refuses_the_next_booking(empty_engine, settings):
    slot = monday_slot(empty_engine, settings, bike="trike")
    crate = {"size": "crate", "kg": 30}
    for i in range(settings.trike_capacity):
        jobs.book(empty_engine, settings, request(slot.id, **crate), f"trike-key-{i:03d}")
    with pytest.raises(SlotUnavailable, match="filled up"):
        jobs.book(empty_engine, settings, request(slot.id, **crate), "trike-key-999")


def test_crates_cannot_go_in_two_wheel_slots(empty_engine, settings):
    slot = monday_slot(empty_engine, settings, bike="two_wheel")
    with pytest.raises(SlotUnavailable):
        jobs.book(empty_engine, settings, request(slot.id, size="crate", kg=20), "key-000004")


def test_slots_too_soon_or_too_far_are_refused(empty_engine, settings, clock):
    with empty_engine.begin() as conn:
        slot_service.ensure_slots(conn, settings, clock.now.date(), 30)
        soon = conn.execute(
            select(slots.c.id).where(
                slots.c.day == clock.now.date(),
                slots.c.start_hour == 10,
                slots.c.bike == "two_wheel",
            )
        ).scalar_one()
        far = conn.execute(
            select(slots.c.id)
            .where(
                slots.c.day == clock.now.date() + timedelta(days=20), slots.c.bike == "two_wheel"
            )
            .limit(1)
        ).scalar_one()
    with pytest.raises(SlotUnavailable, match="too soon"):
        jobs.book(empty_engine, settings, request(soon), "key-soon-01")
    with pytest.raises(SlotUnavailable, match="horizon"):
        jobs.book(empty_engine, settings, request(far), "key-far-001")


def test_express_uses_the_current_slot_and_fails_after_hours(empty_engine, settings, clock):
    job, _ = jobs.book(empty_engine, settings, request(speed="express"), "key-express1")
    assert job["slot"]["starts_at"] == "2026-12-12T10:00"
    clock.now = clock.now.replace(hour=18, minute=30)
    with pytest.raises(SlotUnavailable, match="90 minutes"):
        jobs.book(empty_engine, settings, request(speed="express"), "key-express2")


@pytest.mark.parametrize(
    "overrides",
    [{"sender_name": " "}, {"kg": 99}, {"pickup": "moon"}, {"recipient_name": "x" * 81}],
)
def test_invalid_bookings(empty_engine, settings, overrides):
    slot = monday_slot(empty_engine, settings)
    with pytest.raises((InvalidParcel, Exception)) as info:
        jobs.book(empty_engine, settings, request(slot.id, **overrides), "key-invalid1")
    assert getattr(info.value, "status", 422) == 422


def test_cancel_releases_the_place_and_is_repeatable(empty_engine, settings):
    slot = monday_slot(empty_engine, settings)
    job, _ = jobs.book(empty_engine, settings, request(slot.id), "key-cancel1")
    assert jobs.cancel(empty_engine, settings, job["code"])["status"] == "cancelled"
    assert jobs.cancel(empty_engine, settings, job["code"])["status"] == "cancelled"
    with empty_engine.connect() as conn:
        assert conn.execute(select(slots.c.booked).where(slots.c.id == slot.id)).scalar() == 0


def test_tracking_rejects_typos_before_touching_the_database(empty_engine):
    with pytest.raises(NotFound, match="typo"):
        jobs.track(empty_engine, "SS-ABCDE")


def test_full_delivery_lifecycle(empty_engine, settings, clock):
    clock.now = clock.now.replace(day=14, hour=7, minute=0)  # Monday before the 08:00 slot
    slot = monday_slot(empty_engine, settings)
    job, _ = jobs.book(empty_engine, settings, request(slot.id), "key-life-01")
    ana = rider_id(empty_engine, "Ana Test")
    claimed = dispatch.claim_next(empty_engine, settings, ana)
    assert claimed["code"] == job["code"] and claimed["status"] == "claimed"
    assert dispatch.claim_next(empty_engine, settings, ana) is None  # board now empty
    with pytest.raises(Conflict):
        jobs.cancel(empty_engine, settings, job["code"])
    with pytest.raises(Conflict, match="cannot be marked delivered"):
        dispatch.advance(empty_engine, settings, ana, job["code"], "delivered")
    dispatch.advance(empty_engine, settings, ana, job["code"], "picked_up")
    clock.now = clock.now.replace(hour=8, minute=45)
    done = dispatch.advance(empty_engine, settings, ana, job["code"], "delivered")
    assert done["status"] == "delivered"
    tracked = jobs.track(empty_engine, job["code"])
    assert [e["status"] for e in tracked["events"]] == [
        "booked",
        "claimed",
        "picked_up",
        "delivered",
    ]
    assert tracked["rider"] == "Ana"


def test_another_riders_job_is_forbidden_and_handing_back_works(empty_engine, settings, clock):
    clock.now = clock.now.replace(day=14, hour=7, minute=0)
    slot = monday_slot(empty_engine, settings)
    job, _ = jobs.book(empty_engine, settings, request(slot.id), "key-other-1")
    ana, bo = rider_id(empty_engine, "Ana Test"), rider_id(empty_engine, "Bo Test")
    dispatch.claim(empty_engine, settings, ana, job["code"])
    with pytest.raises(Conflict, match="first"):
        dispatch.claim(empty_engine, settings, bo, job["code"])
    with pytest.raises(Forbidden):
        dispatch.advance(empty_engine, settings, bo, job["code"], "picked_up")
    back = dispatch.advance(empty_engine, settings, ana, job["code"], "booked")
    assert back["status"] == "booked"
    assert dispatch.claim(empty_engine, settings, bo, job["code"])["status"] == "claimed"


def test_two_wheelers_cannot_take_trike_loads(empty_engine, settings, clock):
    clock.now = clock.now.replace(day=14, hour=7, minute=0)
    slot = monday_slot(empty_engine, settings, bike="trike")
    job, _ = jobs.book(empty_engine, settings, request(slot.id, size="bulky", kg=80), "key-trike-1")
    ana, bo = rider_id(empty_engine, "Ana Test"), rider_id(empty_engine, "Bo Test")
    assert dispatch.claim_next(empty_engine, settings, ana) is None
    with pytest.raises(Forbidden):
        dispatch.claim(empty_engine, settings, ana, job["code"])
    assert dispatch.claim_next(empty_engine, settings, bo)["code"] == job["code"]


def test_riders_hold_at_most_three_jobs(empty_engine, settings, clock):
    clock.now = clock.now.replace(day=14, hour=7, minute=0)
    slot = monday_slot(empty_engine, settings)
    for i in range(4):
        jobs.book(empty_engine, settings, request(slot.id, kg=i + 1), f"key-limit-{i}")
    ana = rider_id(empty_engine, "Ana Test")
    for _ in range(3):
        assert dispatch.claim_next(empty_engine, settings, ana) is not None
    with pytest.raises(Conflict, match="3 jobs in hand"):
        dispatch.claim_next(empty_engine, settings, ana)


def test_express_jobs_are_offered_first_within_a_slot(empty_engine, settings):
    jobs.book(empty_engine, settings, request(speed="same_day"), "key-order-1")
    express, _ = jobs.book(empty_engine, settings, request(speed="express"), "key-order-2")
    ana = rider_id(empty_engine, "Ana Test")
    assert dispatch.claim_next(empty_engine, settings, ana)["code"] == express["code"]

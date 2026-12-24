"""Database behaviour: migrations, taking benches, and (on a real server) validators, index use
and visitors racing for the same half hour."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from conftest import TODAY, request_body
from pymongo.errors import DuplicateKeyError, WriteError

from patchwell_repairs.benches import LEAST_FLEXIBLE_FIRST, Benches
from patchwell_repairs.config import DEMO_NOW, Clock
from patchwell_repairs.db import SCHEMA_VERSION, migrate
from patchwell_repairs.errors import SlotTaken
from patchwell_repairs.ledger import Ledger
from patchwell_repairs.models import BookingIn
from patchwell_repairs.seed import seed, session_slots

DAY = date(2027, 1, 23)


def benches(db) -> Benches:
    return Benches(db, Clock(DEMO_NOW), None)


def wants(**changes) -> BookingIn:
    return BookingIn(**request_body(**changes))


def test_migrations_are_idempotent_and_versioned(db):
    assert migrate(db) == SCHEMA_VERSION
    assert db.meta.find_one({"_id": "schema"})["version"] == SCHEMA_VERSION
    assert {"take_a_bench", "ticket", "once"} <= {i["name"] for i in db.slots.list_indexes()}


def test_simple_jobs_go_to_the_specialist(db):
    db.slots.insert_many(session_slots(DAY, ("Ifeoma", "Sunil", "Des")))
    taken = [benches(db).book(wants(start="10:00"), f"key-{n}")[0]["repairer"] for n in range(3)]
    assert taken == ["Des", "Ifeoma", "Sunil"]
    with pytest.raises(SlotTaken):
        benches(db).book(wants(start="10:00"), "key-3")


def test_when_every_bench_is_gone_there_is_nothing_to_offer(db):
    db.slots.insert_many(session_slots(DAY, ("Des",)))
    for n in range(6):
        benches(db).book(wants(), f"key-{n}")
    with pytest.raises(SlotTaken) as refused:
        benches(db).book(wants(), "key-6")
    assert refused.value.details == []
    assert "next session" in refused.value.message


def test_an_empty_ledger_still_gives_odds(db):
    parts = [p for item in Ledger(db).items() for p in item["parts"]]
    assert all(p["odds"]["chance"] == 0.5 and p["odds"]["tried"] == 0 for p in parts)
    assert Ledger(db).totals()["since"] is None


@pytest.mark.mongo
def test_forty_visitors_race_for_three_benches(mongo_db):
    mongo_db.slots.insert_many(session_slots(DAY, ("Des", "Ifeoma", "Sunil")))

    def attempt(n: int):
        try:
            return benches(mongo_db).book(wants(start="10:00", name=f"V{n}"), f"race-{n}")[0]
        except SlotTaken:
            return None

    with ThreadPoolExecutor(16) as pool:
        tickets = [t for t in pool.map(attempt, range(40)) if t]
    assert sorted(t["repairer"] for t in tickets) == ["Des", "Ifeoma", "Sunil"]
    assert mongo_db.slots.count_documents({"status": "booked"}) == 3


@pytest.mark.mongo
def test_one_request_sent_ten_times_at_once_takes_one_bench(mongo_db):
    mongo_db.slots.insert_many(session_slots(DAY, ("Des", "Ifeoma", "Sunil")))
    with ThreadPoolExecutor(10) as pool:
        tickets = list(
            pool.map(lambda _: benches(mongo_db).book(wants(), "same-key")[0], range(10))
        )
    assert len({(t["ref"], t["token"]) for t in tickets}) == 1
    assert mongo_db.slots.count_documents({"status": "booked"}) == 1


@pytest.mark.mongo
@pytest.mark.parametrize(
    "change",
    [
        {"status": "booked"},  # booked by nobody
        {"status": "open", "booking": {"ref": "PC-1"}},  # open, but somebody's there
        {"status": "lost"},
        {"skills": ["plumbing"]},
        {"session": "Saturday"},
    ],
)
def test_the_validator_refuses_impossible_benches(mongo_db, change):
    slot = session_slots(DAY, ("Des",))[0]
    mongo_db.slots.insert_one(slot)
    with pytest.raises(WriteError):
        mongo_db.slots.update_one({"_id": slot["_id"]}, {"$set": change})


@pytest.mark.mongo
def test_two_benches_cannot_share_a_ticket_number(mongo_db):
    slots = session_slots(DAY, ("Des",))[:2]
    for n, slot in enumerate(slots):
        slot["status"] = "booked"
        slot["booking"] = {
            "ref": "PC-1111",
            "token_hash": "x",
            "key": str(n),
            "item": "lamp",
            "part": "shade",
            "name": "Kit",
        }
    mongo_db.slots.insert_one(slots[0])
    with pytest.raises(DuplicateKeyError):
        mongo_db.slots.insert_one(slots[1])


def stages(plan: dict) -> list[str]:
    inner = [plan["inputStage"]] if "inputStage" in plan else plan.get("inputStages", [])
    return [plan["stage"], *(s for p in inner for s in stages(p))]


@pytest.mark.mongo
def test_queries_use_their_indexes(mongo_db):
    seed(mongo_db, DEMO_NOW.date(), demo_bookings=True)
    booking = {"session": TODAY, "skills": "electrics", "status": "open"}
    cases = [
        mongo_db.slots.find(booking).sort(LEAST_FLEXIBLE_FIRST),
        mongo_db.repairs.find({"item": "lamp", "part": "holder"}).sort([("date", -1), ("_id", -1)]),
        mongo_db.repairs.find().sort([("date", -1), ("_id", -1)]).limit(12),
    ]
    for cursor in cases:
        plan = cursor.explain()["queryPlanner"]["winningPlan"]
        used = stages(plan.get("queryPlan", plan))
        assert "IXSCAN" in used
        assert "SORT" not in used, "the index should already be in order"
    search = mongo_db.repairs.find({"words": {"$regex": "^moth"}}).explain("executionStats")
    read = search["executionStats"]["totalDocsExamined"]
    assert read < mongo_db.repairs.count_documents({}) / 4


@pytest.mark.mongo
def test_the_whole_app_runs_on_a_real_server(mongo_db):
    from fastapi.testclient import TestClient

    from patchwell_repairs.app import create_app
    from patchwell_repairs.config import Settings

    name = f"patchwell_app_{uuid.uuid4().hex[:8]}"
    settings = Settings(database=name, bench_token="a-real-code", log_level="WARNING")
    client = TestClient(create_app(settings, Clock(DEMO_NOW)))
    try:
        assert len(client.get("/api/home").json()["sessions"]) == 3
        body = request_body(session=TODAY, start="10:00")
        headers = {"Idempotency-Key": uuid.uuid4().hex}
        assert client.post("/api/bookings", json=body, headers=headers).status_code == 201
        demo = {"Authorization": "Bearer PATCH-BENCH-2027"}
        assert client.get(f"/api/bench?session={TODAY}", headers=demo).status_code == 401
        real = {"Authorization": "Bearer a-real-code"}
        assert client.get(f"/api/bench?session={TODAY}", headers=real).status_code == 200
        assert client.get("/api/ledger?q=moth").json()["total"] > 0
    finally:
        mongo_db.client.drop_database(name)

"""Database behaviour: migrations, conditional updates, and (on a real server) validators,
index use and concurrent claims."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from pymongo.errors import WriteError

from saltmarsh_submissions.config import DEMO_NOW, Clock, Settings
from saltmarsh_submissions.db import SCHEMA_VERSION, migrate
from saltmarsh_submissions.models import SubmissionIn
from saltmarsh_submissions.press import Press
from saltmarsh_submissions.reading import ReadingQueue
from saltmarsh_submissions.seed import seed


def test_migrations_are_idempotent_and_versioned(db):
    assert migrate(db) == SCHEMA_VERSION
    assert db.meta.find_one({"_id": "schema"})["version"] == SCHEMA_VERSION
    names = {i["name"] for i in db.submissions.list_indexes()}
    assert {"queue", "window_genre", "consensus"} <= names


def test_v2_backfills_priority(db):
    db.meta.update_one({"_id": "schema"}, {"$set": {"version": 1}})
    db.submissions.insert_one({"_id": "OLD-1", "status": "received", "reads": []})
    migrate(db)
    assert db.submissions.find_one({"_id": "OLD-1"})["priority"] == 1


def _tiny_window(db, cap):
    db.windows.insert_one(
        {
            "_id": "w",
            "name": "Test window",
            "opens": "2027-03-01",
            "closes": "2027-03-31",
            "cap": cap,
            "received": 0,
            "room": cap,
            "genres": ["Memoir"],
        }
    )


def _body(i, submission):
    return SubmissionIn(
        **{
            **submission,
            "window": "w",
            "genre": "Memoir",
            "title": f"Book {i}",
            "email": f"a{i}@example.com",
        }
    )


def test_a_window_never_takes_more_than_its_cap(db, submission):
    _tiny_window(db, cap=3)
    press = Press(db, Clock(DEMO_NOW), Settings())
    results = []
    for i in range(5):
        try:
            press.submit(_body(i, submission), None)
            results.append("ok")
        except Exception as exc:  # noqa: BLE001 - recording the error code
            results.append(getattr(exc, "code", "?"))
    assert results == ["ok", "ok", "ok", "window_full", "window_full"]
    w = db.windows.find_one({"_id": "w"})
    assert (w["received"], w["room"]) == (3, 0)


def test_claim_skips_what_you_already_read_and_live_leases(db):
    seed(db)
    queue = ReadingQueue(db, Clock(DEMO_NOW), Settings())
    me = db.readers.find_one({"_id": "r-tern"})
    first = queue.claim(me)
    assert first is not None
    sub = db.submissions.find_one({"_id": first["ref"]})
    assert "r-tern" not in sub["read_by"]
    assert sub["lease"]["until"] == DEMO_NOW + timedelta(minutes=45)


@pytest.mark.mongo
def test_validator_rejects_an_overfilled_window(mongo_db):
    _tiny_window(mongo_db, cap=1)
    with pytest.raises(WriteError):
        mongo_db.windows.update_one({"_id": "w"}, {"$inc": {"room": -2}})


@pytest.mark.mongo
def test_concurrent_submissions_respect_the_cap(mongo_db, submission):
    _tiny_window(mongo_db, cap=10)
    press = Press(mongo_db, Clock(DEMO_NOW), Settings())

    def attempt(i):
        try:
            return press.submit(_body(i, submission), None)[0]["ref"]
        except Exception:  # noqa: BLE001
            return None

    with ThreadPoolExecutor(max_workers=8) as pool:
        refs = [r for r in pool.map(attempt, range(30)) if r]
    assert len(refs) == len(set(refs)) == 10
    assert mongo_db.windows.find_one({"_id": "w"})["room"] == 0


@pytest.mark.mongo
def test_concurrent_claims_never_share_a_manuscript(mongo_db):
    seed(mongo_db)
    queue = ReadingQueue(mongo_db, Clock(DEMO_NOW), Settings())
    readers = list(mongo_db.readers.find({"role": "reader"}))
    with ThreadPoolExecutor(max_workers=len(readers)) as pool:
        claimed = [m["ref"] for m in pool.map(queue.claim, readers) if m]
    assert len(claimed) == len(set(claimed)) == len(readers)


@pytest.mark.mongo
def test_the_claim_query_uses_the_queue_index(mongo_db):
    seed(mongo_db)
    plan = mongo_db.command(
        "explain",
        {
            "find": "submissions",
            "filter": {"status": {"$in": ["received", "reading", "tiebreak"]}},
            "sort": {"priority": 1, "received_at": 1},
        },
        verbosity="queryPlanner",
    )
    assert "queue" in str(plan["queryPlanner"]["winningPlan"])


@pytest.mark.mongo
def test_aggregation_matches_mongomock(mongo_db):
    seed(mongo_db)
    genres = list(
        mongo_db.submissions.aggregate(
            [{"$match": {"window": "spring-2027"}}, {"$group": {"_id": "$genre", "n": {"$sum": 1}}}]
        )
    )
    assert sum(g["n"] for g in genres) == 176

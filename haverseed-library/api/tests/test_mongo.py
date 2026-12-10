"""What mongomock cannot show: validators, query plans and real concurrency. CI sets MONGO_URL."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pymongo.errors import WriteError

from haverseed_library.catalogue import Catalogue
from haverseed_library.errors import AllowanceUsed, LibraryError, OutOfStock
from haverseed_library.lineage import ancestry
from haverseed_library.models import LoanIn
from haverseed_library.seed import seed_database

from .conftest import ANN, TODAY, add_batch, add_variety, desk

pytestmark = pytest.mark.mongo


def outcomes(work, jobs, workers=16):
    def attempt(job):
        try:
            return work(job)
        except LibraryError as error:
            return type(error)

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(attempt, jobs))


def test_validators_refuse_negative_stock(mongo_db):
    add_batch(mongo_db, "B1", packets=0)
    with pytest.raises(WriteError):
        mongo_db.batches.update_one({"_id": "B1"}, {"$inc": {"packets": -1}})
    with pytest.raises(WriteError):
        add_batch(mongo_db, "B2", status="lost")


def test_the_last_packets_are_lent_once(mongo_db):
    add_variety(mongo_db)
    add_batch(mongo_db, "B1", packets=4)
    add_batch(mongo_db, "B2", packets=3)

    def borrow(i):
        member = {**ANN, "_id": f"M{i}"}
        return desk(mongo_db).borrow(member, LoanIn(varieties=["test-bean"]), None)[1]

    results = outcomes(borrow, range(40))
    assert results.count(True) == 7
    assert results.count(OutOfStock) == 33
    assert sum(b["packets"] for b in mongo_db.batches.find()) == 0
    assert sum(a["used"] for a in mongo_db.allowances.find()) == 7


def test_allowance_holds_with_many_tabs_open(mongo_db):
    add_variety(mongo_db)
    add_batch(mongo_db, "B1", packets=100)

    def borrow(_):
        return desk(mongo_db).borrow(ANN, LoanIn(varieties=["test-bean"]), None)[1]

    results = outcomes(borrow, range(30))
    assert results.count(True) == 6
    assert results.count(AllowanceUsed) == 24
    assert mongo_db.batches.find_one({"_id": "B1"})["packets"] == 94


def test_a_repeated_request_lends_once(mongo_db):
    add_variety(mongo_db)
    add_batch(mongo_db, "B1", packets=100)
    # A limit that never binds: this test is about the key.
    results = outcomes(
        lambda _: desk(mongo_db, limit=50).borrow(ANN, LoanIn(varieties=["test-bean"]), "same"),
        range(20),
    )
    assert len({loan["id"] for loan, _ in results}) == 1
    assert sum(created for _, created in results) == 1
    assert mongo_db.batches.find_one({"_id": "B1"})["packets"] == 99
    assert mongo_db.allowances.find_one()["used"] == 1


def stages(plan):
    found = [(plan.get("stage"), plan.get("indexName"))]
    for key in ("inputStage", "queryPlan"):
        if key in plan:
            found += stages(plan[key])
    return found


def test_queries_use_their_indexes(mongo_db):
    seed_database(mongo_db, 7, TODAY)
    lendable = {"variety": "magpie-nell", "status": "shelf", "packets": {"$gt": 0}}
    plan = mongo_db.batches.find(lendable).explain()["queryPlanner"]["winningPlan"]
    assert ("IXSCAN", "lendable") in stages(plan)
    plan = mongo_db.batches.find({"parent": "MAG09-01"}).explain()["queryPlanner"]["winningPlan"]
    assert ("IXSCAN", "children") in stages(plan)


def test_seeded_library_reads_the_same_on_a_real_server(mongo_db, client):
    seed_database(mongo_db, 7, TODAY)
    library = Catalogue(mongo_db, TODAY)
    assert library.list() == client.get("/api/varieties").json()
    assert library.stats() == client.get("/api/stats").json()
    page = library.get("magpie-nell")
    assert page == client.get("/api/varieties/magpie-nell").json()
    line = ancestry(mongo_db, page["shelf"][0]["id"])
    assert line[-1]["generation"] == 0

from datetime import date

import pytest
from pymongo.errors import DuplicateKeyError

from haverseed_library.errors import AllowanceUsed, Conflict, NotFound, OutOfStock
from haverseed_library.lending import season_of
from haverseed_library.models import GerminationIn, LoanIn, ReturnIn

from .conftest import ANN, add_batch, add_variety, desk


def used(db, member="A", season=2027):
    return (db.allowances.find_one({"_id": f"{member}:{season}"}) or {"used": 0})["used"]


def test_season_starts_in_october():
    assert season_of(date(2026, 9, 30)) == 2026
    assert season_of(date(2026, 10, 1)) == 2027


def test_lends_the_batch_most_likely_to_grow(db):
    add_variety(db)
    old = [{"on": "2022-11-01", "sown": 50, "sprouted": 50}]
    weak = [{"on": "2026-11-01", "sown": 50, "sprouted": 30}]
    add_batch(db, "OLD", tests=old, packets=5)
    add_batch(db, "WEAK", tests=weak, packets=5)
    add_batch(db, "GOOD", packets=1)
    loans = [desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), None)[0] for _ in range(2)]
    # 4.4 years took the old seed from 100% to about 59%, just behind the weak batch at 60%.
    assert [x["lines"][0]["batch"] for x in loans] == ["GOOD", "WEAK"]


def test_nothing_is_kept_when_one_variety_is_gone(db):
    add_variety(db)
    add_variety(db, "gone-bean")
    add_batch(db, "B1", packets=3)
    add_batch(db, "B2", variety="gone-bean", packets=0)
    with pytest.raises(OutOfStock) as error:
        desk(db).borrow(ANN, LoanIn(varieties=["test-bean", "gone-bean"]), None)
    assert error.value.details == ["gone-bean"]
    assert db.batches.find_one({"_id": "B1"})["packets"] == 3
    assert used(db) == 0
    assert db.loans.count_documents({}) == 0


def test_quarantined_seed_is_never_lent(db):
    add_variety(db)
    add_batch(db, "Q", status="quarantine", packets=10)
    with pytest.raises(OutOfStock):
        desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), None)


def test_allowance_is_per_season(db):
    add_variety(db)
    add_batch(db, "B1", packets=9)
    request = LoanIn(varieties=["test-bean"])
    for _ in range(2):
        desk(db, limit=2).borrow(ANN, request, None)
    with pytest.raises(AllowanceUsed):
        desk(db, limit=2).borrow(ANN, request, None)
    assert db.batches.find_one({"_id": "B1"})["packets"] == 7
    next_season = desk(db, limit=2, today=date(2027, 10, 2))
    assert next_season.borrow(ANN, request, None)[1]


def test_same_key_gives_the_same_loan(db):
    add_variety(db)
    add_variety(db, "other-bean")
    add_batch(db, "B1", packets=3)
    first, created = desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), "k1")
    again, created_again = desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), "k1")
    assert (created, created_again) == (True, False)
    assert again == first
    assert db.batches.find_one({"_id": "B1"})["packets"] == 2
    with pytest.raises(Conflict):
        desk(db).borrow(ANN, LoanIn(varieties=["other-bean"]), "k1")
    someone_else = {**ANN, "_id": "B"}
    assert desk(db).borrow(someone_else, LoanIn(varieties=["test-bean"]), "k1")[1]


def test_a_lost_race_on_the_key_is_undone(db, monkeypatch):
    """Two identical requests pass the first check together; the index lets one through."""
    add_variety(db)
    add_batch(db, "B1", packets=5)
    lending = desk(db)
    winner, _ = lending.borrow(ANN, LoanIn(varieties=["test-bean"]), "k1")
    real, calls = lending._replay, []

    def blind_first_time(*args):
        calls.append(args)
        return None if len(calls) == 1 else real(*args)

    monkeypatch.setattr(lending, "_replay", blind_first_time)
    loser, created = lending.borrow(ANN, LoanIn(varieties=["test-bean"]), "k1")
    assert not created and loser["id"] == winner["id"]
    assert db.batches.find_one({"_id": "B1"})["packets"] == 4
    assert used(db) == 1


def test_unexpected_failure_gives_everything_back(db, monkeypatch):
    add_variety(db)
    add_batch(db, "B1", packets=5)
    lending = desk(db)

    def fail(*_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(type(db.loans), "insert_one", fail)
    with pytest.raises(RuntimeError):
        lending.borrow(ANN, LoanIn(varieties=["test-bean"]), None)
    assert db.batches.find_one({"_id": "B1"})["packets"] == 5
    assert used(db) == 0


@pytest.fixture
def loan(db):
    add_variety(db)
    add_batch(db, "B1", packets=5)
    return desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), None)[0]["id"]


def test_returned_seed_joins_the_family_tree_and_waits(db, loan):
    result = desk(db).bring_back(ANN, loan, ReturnIn(variety="test-bean", packets=4, plants=8))
    batch = db.batches.find_one({"_id": result["id"]})
    assert (batch["parent"], batch["generation"]) == ("B1", 1)
    assert batch["status"] == "quarantine"
    assert batch["garden"] == "Ann's garden"
    assert desk(db).loans("A")[0]["lines"][0]["returned"]


def test_a_packet_comes_back_once(db, loan):
    request = ReturnIn(variety="test-bean", packets=4, plants=8)
    desk(db).bring_back(ANN, loan, request)
    with pytest.raises(Conflict):
        desk(db).bring_back(ANN, loan, request)
    with pytest.raises(NotFound):
        desk(db).bring_back({**ANN, "_id": "B"}, loan, request)
    with pytest.raises(NotFound):
        desk(db).bring_back(ANN, loan, ReturnIn(variety="kale", packets=1, plants=8))


def test_shelving_needs_a_germination_test(db, loan):
    request = ReturnIn(variety="test-bean", packets=4, plants=8)
    batch = desk(db).bring_back(ANN, loan, request)["id"]
    with pytest.raises(Conflict, match="germination test"):
        desk(db).review(batch, "shelve")
    desk(db).record_test(batch, GerminationIn(sown=20, sprouted=19))
    assert desk(db).review(batch, "shelve")["status"] == "shelf"
    with pytest.raises(Conflict, match="already"):
        desk(db).review(batch, "reject")
    with pytest.raises(NotFound):
        desk(db).review("nope", "reject")


def test_crossed_seed_is_refused_at_once(db):
    add_variety(db, pollination="insect", isolation_m=500)
    add_batch(db, "B1")
    loan = desk(db).borrow(ANN, LoanIn(varieties=["test-bean"]), None)[0]["id"]
    request = ReturnIn(variety="test-bean", packets=4, plants=8, nearest_m=20)
    result = desk(db).bring_back(ANN, loan, request)
    assert result["verdict"] == "crossed"
    assert db.batches.find_one({"_id": result["id"]})["status"] == "rejected"
    with pytest.raises(NotFound):
        desk(db).record_test(result["id"], GerminationIn(sown=20, sprouted=19))


def test_the_unique_index_is_the_last_line_of_defence(db, loan):
    desk(db).bring_back(ANN, loan, ReturnIn(variety="test-bean", packets=4, plants=8))
    with pytest.raises(DuplicateKeyError):
        add_batch(db, "FORGED", "B1", loan=loan)

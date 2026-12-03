from datetime import date, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from wendlecombe_food_bank.catalogue import Category
from wendlecombe_food_bank.errors import Conflict
from wendlecombe_food_bank.inventory import (
    Inventory,
    LiveStock,
    SnapshotStock,
    build_batches,
    shelf_status,
    usable_until,
)
from wendlecombe_food_bank.models import DonationIn

from .conftest import TODAY, donate


def line(sku, quantity, best_before):
    return {"sku": sku, "quantity": quantity, "best_before": best_before}


def test_usable_until_applies_the_category_grace_period():
    assert usable_until("baked-beans", date(2026, 12, 1)) == date(2027, 3, 1)  # 90 days
    assert usable_until("uht-milk", date(2026, 12, 1)) == date(2026, 12, 1)  # none


def test_intake_merges_duplicate_lines_and_rejects_out_of_policy_food():
    payload = DonationIn(
        source="public",
        donor="Mrs Example",
        lines=[
            line("baked-beans", 3, "2027-01-01"),
            line("baked-beans", 2, "2027-01-01"),
            line("uht-milk", 4, "2026-12-02"),  # yesterday: milk has no grace
            line("tuna", 1, "2026-10-01"),  # two months past: tins may still go out
        ],
    )
    batches, rejected = build_batches(payload, TODAY)
    assert [(b["sku"], b["quantity"]) for b in batches] == [("baked-beans", 5), ("tuna", 1)]
    assert len(rejected) == 1 and "UHT" in rejected[0] and "0-day limit" in rejected[0]


def test_snapshot_takes_first_expiry_first_and_skips_unusable(db):
    donate(
        db,
        [
            line("baked-beans", 5, "2027-05-01"),
            line("chickpeas", 5, "2027-01-01"),
            line("carrots", 5, "2026-09-01"),
        ],
    )  # carrots usable until 30 Nov: expired
    snap = Inventory(db).snapshot(TODAY)
    taken = snap.take(Category.TINNED_VEG, frozenset({"baked-beans", "chickpeas", "carrots"}), 7)
    assert [(a.sku, a.quantity) for a in taken] == [("chickpeas", 5), ("baked-beans", 2)]
    assert db.batches.find_one({"sku": "chickpeas"})["quantity"] == 5  # snapshot is local


def test_live_stock_decrements_and_never_goes_negative(db):
    donate(db, [line("tea", 3, "2027-06-01")])
    stock = LiveStock(db, TODAY)
    first = stock.take(Category.TEA_COFFEE, frozenset({"tea"}), 2)
    second = stock.take(Category.TEA_COFFEE, frozenset({"tea"}), 2)
    assert sum(a.quantity for a in first) == 2
    assert sum(a.quantity for a in second) == 1
    assert db.batches.find_one({"sku": "tea"})["quantity"] == 0
    stock.release(first + second)
    assert db.batches.find_one({"sku": "tea"})["quantity"] == 3


def test_allocations_flag_food_past_best_before(db):
    donate(db, [line("peaches", 2, "2026-11-20")])
    taken = LiveStock(db, TODAY).take(Category.TINNED_FRUIT, frozenset({"peaches"}), 1)
    assert taken[0].past_best_before is True


def test_idempotent_donation_is_replayed_not_duplicated(db):
    lines = [line("soap", 4, "2029-01-01")]
    first = donate(db, lines, key="till-receipt-0001")
    again = donate(db, lines, key="till-receipt-0001")
    assert again.replayed and again.id == first.id
    assert db.batches.count_documents({}) == 1
    with pytest.raises(Conflict):
        donate(db, [line("soap", 5, "2029-01-01")], key="till-receipt-0001")


def test_interrupted_donation_is_repaired_on_retry(db):
    lines = [line("soap", 4, "2029-01-01"), line("tea", 1, "2027-01-01")]
    receipt = donate(db, lines, key="crashed-before-stock")
    # Simulate a crash between writing the donation and its stock.
    db.batches.delete_many({"donation_id": receipt.id})
    db.donations.update_one({"_id": receipt.id}, {"$set": {"state": "receiving"}})
    donate(db, lines, key="crashed-before-stock")
    assert db.batches.count_documents({"donation_id": receipt.id}) == 2
    assert db.donations.find_one({"_id": receipt.id})["state"] == "received"


def test_write_off_moves_expired_stock_to_the_waste_log(db):
    donate(db, [line("uht-milk", 6, "2026-12-05"), line("tea", 2, "2027-12-01")])
    inventory = Inventory(db)
    assert inventory.write_off_expired(TODAY) == 0
    assert inventory.write_off_expired(TODAY + timedelta(days=3)) == 1
    waste = db.writeoffs.find_one()
    assert waste["sku"] == "uht-milk" and waste["quantity"] == 6 and waste["grams"] == 6180
    assert db.batches.find_one({"sku": "uht-milk"})["quantity"] == 0


@pytest.mark.parametrize(
    "cover,status",
    [
        (None, "plenty"),
        (0.0, "urgent"),
        (2.9, "urgent"),
        (3, "low"),
        (6.9, "low"),
        (7, "ok"),
        (20.9, "ok"),
        (21, "plenty"),
    ],
)
def test_shelf_status_thresholds(cover, status):
    assert shelf_status(cover) == status


def test_shelf_reports_cover_from_recent_usage(db):
    donate(db, [line("tea", 10, "2027-06-01")])
    db.parcels.insert_one(
        {
            "_id": "P00001",
            "packed_on": "2026-11-20",
            "status": "collected",
            "lines": [{"category": "tea_coffee", "packed": 28}],
        }
    )
    shelf = Inventory(db).shelf(TODAY)
    tea = next(c for c in shelf.categories if c.category == "tea_coffee")
    assert tea.units == 10 and tea.daily_use == 1.0 and tea.days_of_cover == 10.0
    assert tea.status == "ok"
    assert all(c.status == "plenty" for c in shelf.categories if c.daily_use == 0)


@settings(max_examples=40, deadline=None)
@given(
    stock=st.lists(st.integers(min_value=1, max_value=20), min_size=1, max_size=6),
    requests=st.lists(st.integers(min_value=1, max_value=15), min_size=1, max_size=8),
)
def test_snapshot_allocation_conserves_stock(stock, requests):
    batches = [
        {
            "_id": f"B{i:06d}",
            "sku": "tea",
            "category": "tea_coffee",
            "quantity": q,
            "best_before": "2027-01-01",
            "usable_until": f"2027-01-{i + 1:02d}",
        }
        for i, q in enumerate(stock)
    ]
    snap = SnapshotStock([dict(b) for b in batches], TODAY)
    handed_out = 0
    for r in requests:
        taken = snap.take(Category.TEA_COFFEE, frozenset({"tea"}), r)
        got = sum(a.quantity for a in taken)
        assert got <= r
        handed_out += got
    left = sum(b["quantity"] for rows in snap.by_category.values() for b in rows)
    assert handed_out + left == sum(stock)
    assert handed_out == min(sum(stock), sum(requests))

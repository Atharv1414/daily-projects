"""Behaviour that only a real MongoDB server can prove: validators, index use and
concurrency. Skipped unless MONGO_URL is set (CI sets it)."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from pymongo.errors import WriteError

from wendlecombe_food_bank.catalogue import Category
from wendlecombe_food_bank.errors import Conflict
from wendlecombe_food_bank.inventory import LiveStock
from wendlecombe_food_bank.models import ParcelRequest

from .conftest import TODAY, add_voucher, donate, service, stock_everything

pytestmark = pytest.mark.mongo


def test_validator_rejects_negative_stock(mongo_db):
    donate(mongo_db, [{"sku": "tea", "quantity": 2, "best_before": "2027-01-01"}])
    with pytest.raises(WriteError):
        mongo_db.batches.update_one({"sku": "tea"}, {"$set": {"quantity": -1}})


def test_fefo_query_uses_the_partial_index(mongo_db):
    stock_everything(mongo_db, quantity=3)
    plan = (
        mongo_db.batches.find(
            {
                "category": "tinned_veg",
                "quantity": {"$gt": 0},
                "usable_until": {"$gte": "2026-12-03"},
                "sku": {"$in": ["baked-beans"]},
            }
        )
        .sort([("usable_until", 1), ("_id", 1)])
        .explain()
    )
    assert "fefo" in str(plan["queryPlanner"]["winningPlan"])


def test_concurrent_packers_never_oversell(mongo_db):
    donate(mongo_db, [{"sku": "tea", "quantity": 40, "best_before": "2027-01-01"}])

    def grab(_):
        return sum(
            a.quantity
            for a in LiveStock(mongo_db, TODAY).take(Category.TEA_COFFEE, frozenset({"tea"}), 3)
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        handed_out = sum(pool.map(grab, range(30)))
    assert handed_out == 40
    assert mongo_db.batches.find_one({"sku": "tea"})["quantity"] == 0


def test_two_packers_racing_for_one_voucher(mongo_db):
    stock_everything(mongo_db)
    add_voucher(mongo_db)
    svc = service(mongo_db)

    def pack(_):
        try:
            return svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY).id
        except Conflict:
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(pack, range(4)))
    assert sum(r is not None for r in results) == 1
    assert mongo_db.parcels.count_documents({}) == 1

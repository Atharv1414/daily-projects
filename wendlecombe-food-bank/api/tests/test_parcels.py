import pytest

from wendlecombe_food_bank.catalogue import Category, Diet
from wendlecombe_food_bank.errors import Conflict, Forbidden, InvalidState, NeedsReview, NotFound
from wendlecombe_food_bank.inventory import Inventory
from wendlecombe_food_bank.models import ParcelRequest
from wendlecombe_food_bank.parcels import fill_parcel, summarise

from .conftest import TODAY, add_voucher, donate, service, stock_everything


def total_stock(db):
    return sum(b["quantity"] for b in db.batches.find())


def test_full_parcel_is_packed_from_complete_stock(db):
    stock_everything(db)
    add_voucher(db, adults=2, children=1)
    parcel = service(db).pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    assert parcel.short == []
    assert parcel.items_packed == parcel.items_wanted == 22
    assert db.vouchers.find_one()["status"] == "redeemed"
    assert total_stock(db) == 50 * 30 - 22


def test_vegetarian_parcel_substitutes_beans_for_meat(db):
    donate(
        db,
        [
            {"sku": "tuna", "quantity": 20, "best_before": "2027-06-01"},
            {"sku": "baked-beans", "quantity": 20, "best_before": "2027-06-01"},
        ],
    )
    lines = fill_parcel(Inventory(db).snapshot(TODAY), 1, 0, frozenset({Diet.VEGETARIAN}))
    protein = [line for line in lines if line.category is Category.TINNED_PROTEIN][0]
    assert protein.packed == 0
    sub = [line for line in lines if line.substituted_from is Category.TINNED_PROTEIN][0]
    assert sub.category is Category.TINNED_VEG and sub.packed == 2
    plan = summarise("WFB-AAAA-BBBB", 1, 0, frozenset({Diet.VEGETARIAN}), lines)
    assert "Tinned meat & fish: 0 short" not in plan.short
    assert any(s.startswith("Tea & coffee") for s in plan.short)  # nothing else in stock


def test_plan_does_not_touch_stock(db):
    stock_everything(db)
    add_voucher(db)
    before = total_stock(db)
    plan = service(db).plan(
        ParcelRequest(voucher="WFB-AAAA-BBBB"), Inventory(db).snapshot(TODAY), "volunteer", TODAY
    )
    assert plan.items_packed == 13
    assert total_stock(db) == before
    assert db.vouchers.find_one()["status"] == "issued"


def test_household_overrides_change_the_parcel(db):
    stock_everything(db)
    add_voucher(db, adults=1, children=0)
    request = ParcelRequest(voucher="WFB-AAAA-BBBB", adults=2, children=2, diets=[Diet.NO_COOKER])
    parcel = service(db).pack(request, "volunteer", TODAY)
    assert parcel.adults == 2 and parcel.children == 2
    skus = {a.sku for line in parcel.lines for a in line.allocations}
    assert not skus & {"pasta", "rice", "porridge"}


def test_a_voucher_can_only_be_used_once(db):
    stock_everything(db)
    add_voucher(db)
    svc = service(db)
    svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    with pytest.raises(Conflict):
        svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)


@pytest.mark.parametrize(
    "kwargs,error",
    [
        ({"expires": "2026-12-02"}, InvalidState),
        ({"status": "void"}, InvalidState),
        ({"status": "redeemed", "redeemed_on": "2026-12-01"}, Conflict),
    ],
)
def test_unusable_vouchers_are_refused(db, kwargs, error):
    add_voucher(db, **kwargs)
    with pytest.raises(error):
        service(db).pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)


def test_unknown_voucher_is_not_found(db):
    with pytest.raises(NotFound):
        service(db).voucher("WFB-ZZZZ-ZZZZ", TODAY)


def test_allowance_needs_a_coordinator(db):
    stock_everything(db)
    for i, day in enumerate(["2026-07-01", "2026-09-01", "2026-11-01"]):
        add_voucher(db, code=f"WFB-OLD{i}-AAAA", status="redeemed", issued=day, redeemed_on=day)
    add_voucher(db)
    svc = service(db)
    assert svc.voucher("WFB-AAAA-BBBB", TODAY).redemptions_in_window == 3
    with pytest.raises(NeedsReview) as info:
        svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    assert info.value.details == [{"redemptions_in_window": 3, "limit": 3}]
    with pytest.raises(Forbidden):
        svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB", override_review=True), "volunteer", TODAY)
    parcel = svc.pack(
        ParcelRequest(voucher="WFB-AAAA-BBBB", override_review=True), "coordinator", TODAY
    )
    assert parcel.reviewed_by_coordinator


def test_old_redemptions_fall_out_of_the_window(db):
    for i, day in enumerate(["2026-01-05", "2026-02-05", "2026-03-05"]):
        add_voucher(db, code=f"WFB-OLD{i}-AAAA", status="redeemed", issued=day, redeemed_on=day)
    add_voucher(db)
    assert service(db).voucher("WFB-AAAA-BBBB", TODAY).redemptions_in_window == 0


def test_cancel_returns_food_and_frees_the_voucher(db):
    stock_everything(db)
    add_voucher(db)
    svc = service(db)
    before = total_stock(db)
    parcel = svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    cancelled = svc.cancel(parcel.id, TODAY)
    assert cancelled.status == "cancelled"
    assert total_stock(db) == before
    assert db.vouchers.find_one()["status"] == "issued"
    with pytest.raises(InvalidState):
        svc.collect(parcel.id, TODAY)


def test_collect_is_a_one_way_transition(db):
    stock_everything(db)
    add_voucher(db)
    svc = service(db)
    parcel = svc.pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    assert svc.collect(parcel.id, TODAY).status == "collected"
    with pytest.raises(InvalidState):
        svc.cancel(parcel.id, TODAY)


def test_failed_packing_is_rolled_back(db, monkeypatch):
    stock_everything(db)
    add_voucher(db)
    before = total_stock(db)

    def broken_insert(*_args, **_kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(db.parcels, "insert_one", broken_insert)
    with pytest.raises(RuntimeError):
        service(db).pack(ParcelRequest(voucher="WFB-AAAA-BBBB"), "volunteer", TODAY)
    assert total_stock(db) == before
    assert db.vouchers.find_one()["status"] == "issued"
    assert "redeemed_on" not in db.vouchers.find_one()

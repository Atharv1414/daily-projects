"""Hidden acceptance tests. The agent never sees these: they catch patches that only fit the visible tests."""

from datetime import date
from decimal import Decimal

from blockledger.apportion import apportion
from blockledger.budget import management_fee_with_vat, reserve_contribution
from blockledger.dates import add_months, next_demand_date
from blockledger.demands import Cost, Demand, demand_is_payable, recoverable_pence
from blockledger.interest import days_late, late_interest
from blockledger.money import to_money
from blockledger.section20 import agreement_needs_consultation, works_need_consultation


def test_h_threshold_boundaries_other_split():
    assert works_need_consultation(1000_00, {"a": 1, "b": 1, "c": 1, "d": 1}) is False
    assert works_need_consultation(1000_04, {"a": 1, "b": 1, "c": 1, "d": 1}) is True


def test_h_qlta_boundary():
    assert agreement_needs_consultation(400_00, {"a": 1, "b": 1, "c": 1, "d": 1}, months=36) is False
    assert agreement_needs_consultation(404_00, {"a": 1, "b": 1, "c": 1, "d": 1}, months=36) is True


def test_h_largest_remainder_with_many_flats():
    parts = apportion(100, {"z": 1, "y": 1, "x": 1, "w": 4})
    assert parts == {"z": 14, "y": 14, "x": 15, "w": 57}


def test_h_percentages_that_do_not_sum_to_100():
    assert apportion(90_00, {"1": 10, "2": 20}) == {"1": 30_00, "2": 60_00}


def test_h_michaelmas_and_year_rollover():
    assert next_demand_date(date(2026, 3, 25)) == date(2026, 9, 29)
    assert next_demand_date(date(2026, 10, 1)) == date(2027, 3, 25)
    assert next_demand_date(date(2026, 3, 24)) == date(2026, 3, 25)


def test_h_add_months_leap_year_and_plain():
    assert add_months(date(2027, 8, 31), 6) == date(2028, 2, 29)
    assert add_months(date(2026, 1, 15), 18) == date(2027, 7, 15)


def test_h_18_month_boundary():
    demand = Demand(date(2026, 7, 10), True, True)
    assert recoverable_pence([Cost("x", date(2025, 1, 10), 100)], demand) == 100
    late = Demand(date(2026, 7, 11), True, True)
    assert recoverable_pence([Cost("x", date(2025, 1, 10), 100)], late) == 0
    noticed = Cost("x", date(2025, 1, 10), 100, notified=date(2026, 6, 1))
    assert recoverable_pence([noticed], late) == 100


def test_h_payable_needs_both():
    assert demand_is_payable(Demand(date(2026, 3, 25), False, True)) is False
    assert demand_is_payable(Demand(date(2026, 3, 25), False, False)) is False


def test_h_interest_other_values():
    assert days_late(date(2026, 2, 1), date(2026, 3, 1)) == 28
    assert days_late(date(2026, 3, 1), date(2026, 2, 1)) == 0
    assert late_interest(Decimal("2500"), Decimal("3.5"), date(2026, 1, 1), date(2026, 4, 1)) == Decimal("46.23")


def test_h_rounding():
    assert to_money("0.125") == Decimal("0.13")
    assert to_money("-0.125") == Decimal("-0.13")


def test_h_budget():
    assert management_fee_with_vat(Decimal("185.50"), 8) == Decimal("1780.80")
    assert reserve_contribution(Decimal("5000"), Decimal("6000"), Decimal("750")) == Decimal("0.00")
    assert reserve_contribution(Decimal("5000"), Decimal("1000"), Decimal("750")) == Decimal("750.00")

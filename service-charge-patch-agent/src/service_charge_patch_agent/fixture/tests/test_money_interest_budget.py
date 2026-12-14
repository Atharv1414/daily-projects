from datetime import date
from decimal import Decimal

from blockledger.budget import management_fee_with_vat, reserve_contribution
from blockledger.interest import days_late, late_interest
from blockledger.money import to_money


def test_halves_round_up():
    assert to_money("2.345") == Decimal("2.35")


def test_days_late_counts_calendar_days():
    assert days_late(date(2026, 3, 1), date(2026, 3, 31)) == 30


def test_late_interest_is_base_plus_four_actual_365():
    assert late_interest(Decimal("1000"), Decimal("4.75"), date(2026, 3, 1), date(2026, 3, 31)) == Decimal("7.19")


def test_management_fee_includes_vat():
    assert management_fee_with_vat(Decimal("200"), 12) == Decimal("2880.00")


def test_reserve_never_overshoots_the_target():
    assert reserve_contribution(Decimal("10000"), Decimal("9500"), Decimal("2000")) == Decimal("500.00")

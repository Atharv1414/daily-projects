from decimal import Decimal

from blockledger.section20 import (
    agreement_needs_consultation,
    recoverable_without_consultation,
    works_need_consultation,
)


def test_exactly_250_does_not_need_consultation():
    assert works_need_consultation(500_00, {"1": 1, "2": 1}) is False


def test_over_250_needs_consultation():
    assert works_need_consultation(600_00, {"1": 1, "2": 1}) is True


def test_long_agreement_over_100_a_year_needs_consultation():
    assert agreement_needs_consultation(300_00, {"1": 1, "2": 1}, months=24) is True


def test_short_agreement_never_needs_consultation():
    assert agreement_needs_consultation(300_00, {"1": 1, "2": 1}, months=12) is False


def test_cap_without_consultation():
    capped = recoverable_without_consultation(900_00, {"1": 1, "2": 2})
    assert capped == {"1": Decimal("250"), "2": Decimal("250")}

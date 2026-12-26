from datetime import date
from decimal import Decimal

import pytest

from leave_booking import entitlement as ent
from leave_booking.errors import DomainError


@pytest.mark.parametrize("days_per_week, expected", [(5, 28), (3, 16.8), (6, 28), (1, 5.6)])
def test_statutory_minimum_is_5_6_weeks_capped_at_28(days_per_week, expected):
    assert ent.statutory_minimum(days_per_week) == pytest.approx(expected)


@pytest.mark.parametrize("days_per_week, expected", [(5, 33), (4, 26.5), (3, 20), (6, 33)])
def test_full_year_allowance_pro_rata_rounds_up_to_half_days(days_per_week, expected):
    assert ent.full_year_allowance(25, 8, days_per_week) == expected


def test_allowance_rejects_impossible_patterns():
    with pytest.raises(DomainError):
        ent.full_year_allowance(25, 8, 0)


def test_statutory_check():
    ent.check_statutory(20, 8, 5)  # exactly 28: allowed
    with pytest.raises(DomainError) as exc:
        ent.check_statutory(19, 8, 5)
    assert exc.value.code == "below_statutory_minimum"
    assert exc.value.details == {"allowance": 27, "statutory_minimum": 28}


def test_service_fraction_for_starters_and_leavers():
    assert ent.service_fraction(2027, date(2020, 1, 1), None) == 1
    assert ent.service_fraction(2027, date(2027, 7, 1), None) == pytest.approx(184 / 365)
    assert ent.service_fraction(2027, date(2020, 1, 1), date(2027, 3, 31)) == pytest.approx(90 / 365)
    assert ent.service_fraction(2027, date(2028, 1, 1), None) == 0
    assert ent.pro_rata_allowance(33, 184 / 365) == 17  # 16.63 rounds up to 17


def test_round_up_half_ignores_float_noise():
    assert ent.round_up_half(26.000000001) == 26
    assert ent.round_up_half(26.01) == 26.5


@pytest.mark.parametrize("unused, expected", [(-2, 0), (3.5, 3.5), (12, 5)])
def test_carry_forward_is_capped_and_never_negative(unused, expected):
    assert ent.carry_forward(unused) == expected


def test_daily_rate_and_rounding_to_pence():
    assert ent.daily_rate(Decimal("26000"), 5) == Decimal("100")
    assert ent.to_pence(Decimal("2") / Decimal("3")) == Decimal("0.67")

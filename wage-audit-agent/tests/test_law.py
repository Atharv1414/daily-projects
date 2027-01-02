from __future__ import annotations

from datetime import date

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wage_audit_agent import law
from wage_audit_agent.law import ADULT, APPRENTICE, EIGHTEEN, YOUNG, Payslip, Shift

TODAY = date(2026, 7, 10)
BORN = date(1990, 5, 5)


def day(minutes: int, rest: int = 0, travel: int = 0) -> Shift:
    return Shift(date(2026, 5, 4), "S01", 480, 480 + minutes, rest, travel)


def run(shifts, slip, month=date(2026, 5, 1), born=BORN, since=None):
    return law.check(born, since, month, shifts, slip, TODAY)


@pytest.mark.parametrize(
    ("day_", "adult"),
    [(date(2025, 4, 1), 1221), (date(2026, 3, 31), 1221), (date(2026, 4, 1), 1271)],
)
def test_rates_change_on_the_first_of_april(day_, adult):
    assert law.rates_on(day_)[ADULT] == adult


def test_no_rate_is_guessed():
    with pytest.raises(ValueError, match="no rates"):
        law.rates_on(date(2025, 3, 31))


@pytest.mark.parametrize(
    ("born", "since", "on", "expected"),
    [
        (date(2005, 5, 1), None, date(2026, 5, 1), ADULT),  # 21 today
        (date(2005, 5, 2), None, date(2026, 5, 1), EIGHTEEN),  # 21 tomorrow
        (date(2008, 5, 1), None, date(2026, 5, 1), EIGHTEEN),
        (date(2008, 5, 2), None, date(2026, 5, 1), YOUNG),
        (date(2004, 2, 29), None, date(2025, 2, 28), EIGHTEEN),
        (date(2004, 2, 29), None, date(2025, 3, 1), ADULT),
        (date(2007, 6, 1), date(2024, 9, 1), date(2026, 5, 1), APPRENTICE),  # 18, second year
        (date(2000, 1, 1), date(2025, 9, 1), date(2026, 5, 1), APPRENTICE),  # 26, first year
        (date(2000, 1, 1), date(2025, 5, 1), date(2026, 5, 1), ADULT),  # first year just over
        (date(2000, 1, 1), date(2026, 6, 1), date(2026, 5, 1), ADULT),  # not started
    ],
)
def test_bands(born, since, on, expected):
    assert law.band(born, since, on) == expected


def test_exact_pay_is_never_a_penny_short():
    for minutes in range(1, 400, 7):
        assert run([day(minutes)], Payslip(minutes, 1271, 0, {})).shortfall == 0


def test_travel_counts_and_breaks_do_not():
    result = run([day(510, rest=30, travel=60)], Payslip(480, 1271, 0, {}))
    assert (result.worked_minutes, result.travel_minutes) == (480, 60)
    assert result.shortfall == 1271


def test_overtime_premium_does_not_hide_low_pay():
    low = run([day(600)], Payslip(600, 1171, 5000, {}))
    assert low.shortfall == 1000


def test_uniform_charges_reduce_counted_pay():
    assert run([day(600)], Payslip(600, 1271, 0, {"uniform": 3800})).shortfall == 3800


def test_arrears_use_the_current_rate_for_the_band_at_the_time():
    """GOV.UK: underpayment / rate then x rate now."""
    march = run([day(600)], Payslip(600, 1121, 0, {}), month=date(2026, 3, 1))
    assert march.shortfall == 1000
    assert march.arrears == 1041  # 1000 / 12.21 x 12.71 = 1040.9
    young = run([day(600)], Payslip(600, 900, 0, {}), month=date(2026, 3, 1), born=date(2005, 3, 2))
    assert young.band == EIGHTEEN
    assert young.arrears == 1085  # 18 to 20 then, so the 18 to 20 rate now


@given(st.integers(60, 12000), st.integers(0, 2000), st.integers(0, 600))
def test_paying_more_never_makes_it_worse(minutes, rate, extra):
    low = run([day(minutes)], Payslip(minutes, rate, 0, {}))
    high = run([day(minutes)], Payslip(minutes, rate + extra, 0, {}))
    assert high.shortfall <= low.shortfall
    assert (low.shortfall == 0) == (low.arrears == 0)

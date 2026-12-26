from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from probate_case_agent.tax import Will, inheritance_tax

pounds = st.integers(0, 5_000_000)


@pytest.mark.parametrize(
    ("gross", "home", "debts", "will", "due"),
    [
        (325_000, 0, 0, Will(), 0),
        (325_001, 0, 0, Will(), 0),  # 40p rounds down
        (600_000, 350_000, 0, Will(home_to_descendants=True), 40_000),
        (1_000_000, 0, 0, Will(spouse_percent=50), 70_000),
        (2_350_000, 500_000, 0, Will(home_to_descendants=True), 810_000),  # home band just gone
        (100_000, 0, 250_000, Will(), 0),
    ],
)
def test_worked_examples(gross, home, debts, will, due):
    assert inheritance_tax(gross, home, debts, will).due == due


def test_home_allowance_counts_only_the_share_not_going_to_the_spouse():
    will = Will(spouse_percent=50, home_to_descendants=True)
    assert inheritance_tax(1_200_000, 200_000, 0, will).residence == 100_000


@given(pounds, pounds, st.booleans(), st.integers(0, 100), st.integers(0, 100))
def test_a_richer_estate_never_pays_less(gross, extra, home, spouse, transferred):
    will = Will(spouse, 0, home, transferred)
    house = gross // 2
    poorer = inheritance_tax(gross, house, 0, will)
    richer = inheritance_tax(gross + extra, house, 0, will)
    assert 0 <= poorer.due <= richer.due
    assert poorer.due <= gross * 40 // 100


@given(pounds)
def test_nothing_is_due_when_everything_goes_to_the_spouse(gross):
    assert inheritance_tax(gross, 0, 0, Will(spouse_percent=100)).due == 0

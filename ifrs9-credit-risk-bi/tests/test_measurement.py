"""The impairment formula, on cases small enough to work out by hand."""

import duckdb
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from ifrs9_credit_risk_bi.warehouse import sql_steps

BASE = "[{'w': 1.0, 'pd_x': 1.0, 'lgd_x': 1.0}]"


@pytest.fixture(scope="module")
def calc():
    con = duckdb.connect()
    con.execute(dict(sql_steps())["03_macros.sql"])
    return lambda sql: con.execute(f"select {sql}").fetchone()[0]


def ecl(calc, stage, balance=1000, undrawn=0, pd=0.1, lgd=0.5, life=5, rate=0.0, scenarios=BASE):
    inputs = f"{stage}, {balance}, {undrawn}, {pd}, {lgd}, {life}, {rate}, {scenarios}"
    return calc(f"ecl({inputs})")


def test_stage_1_is_one_year_of_losses(calc):
    assert ecl(calc, 1) == pytest.approx(1000 * 0.1 * 0.5)


def test_stage_2_is_the_whole_life(calc):
    assert ecl(calc, 2) == pytest.approx(1000 * (1 - 0.9**5) * 0.5)


def test_stage_3_is_certain_to_default(calc):
    assert ecl(calc, 3) == pytest.approx(500)


def test_stage_1_stops_at_the_end_of_a_short_loan(calc):
    assert ecl(calc, 1, life=0.5) == pytest.approx(1000 * (1 - 0.9**0.5) * 0.5)
    assert ecl(calc, 1, life=0.5) == pytest.approx(ecl(calc, 2, life=0.5))


def test_losses_are_discounted_from_the_middle_of_the_horizon(calc):
    assert ecl(calc, 2, rate=0.08) == pytest.approx(ecl(calc, 2) / 1.08**2.5)
    assert ecl(calc, 3, rate=0.08) == pytest.approx(500)


def test_unused_card_limit_counts_until_default(calc):
    assert ecl(calc, 1, undrawn=400) == pytest.approx(1.4 * ecl(calc, 1))
    assert ecl(calc, 3, undrawn=400) == pytest.approx(500)
    assert calc("drawable(600, 1000, 0.5)") == 200
    assert calc("drawable(1100, 1000, 0.5)") == 0


def test_scenarios_are_weighted_after_the_calculation(calc):
    """The loss of the average scenario is not the average loss: lifetime PD is not linear."""
    two = "[{'w': 0.5, 'pd_x': 0.5, 'lgd_x': 1.0}, {'w': 0.5, 'pd_x': 3.0, 'lgd_x': 1.0}]"
    expected = 500 * (0.5 * (1 - 0.95**5) + 0.5 * (1 - 0.7**5))
    assert ecl(calc, 2, scenarios=two) == pytest.approx(expected)
    averaged = "[{'w': 1.0, 'pd_x': 1.75, 'lgd_x': 1.0}]"
    assert ecl(calc, 2, scenarios=two) != pytest.approx(ecl(calc, 2, scenarios=averaged), rel=0.01)


def test_severity_never_passes_one(calc):
    harsh = "[{'w': 1.0, 'pd_x': 50.0, 'lgd_x': 9.0}]"
    assert ecl(calc, 2, scenarios=harsh) <= 1000
    assert ecl(calc, 3, scenarios=harsh) == 1000


@settings(max_examples=60, deadline=None)
@given(
    pd=st.floats(0.0001, 0.6),
    lgd=st.floats(0.05, 1),
    life=st.floats(0.1, 30),
    rate=st.floats(0, 0.3),
)
def test_losses_are_bounded_and_rise_with_risk(calc, pd, lgd, life, rate):
    args = {"lgd": f"{lgd}::double", "life": f"{life}::double", "rate": f"{rate}::double"}
    now = ecl(calc, 2, pd=f"{pd}::double", **args)
    worse = ecl(calc, 2, pd=f"{min(0.9, pd * 1.3)}::double", **args)
    assert 0 <= now <= worse <= 1000 * lgd + 1e-9 <= ecl(calc, 3, **args) + 1e-6

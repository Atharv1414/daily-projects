import numpy as np
import pandas as pd

from leisure_membership_pricing import config as c
from leisure_membership_pricing.pilot import _diff_in_diff, _ratio_of_ratios, naive_before_after


def groups(rates_c0, rates_c1, rates_t0, rates_t1):
    members = np.array([1000.0, 1000.0, 1000.0, 1000.0])
    leavers = members * np.array([rates_c0, rates_c1, rates_t0, rates_t1])
    return {"members": members, "leavers": leavers}


def test_ratio_of_ratios_removes_a_shared_shock():
    # a shock multiplies churn by 1.5 everywhere; the treatment adds 20% on top
    g = groups(0.03, 0.045, 0.03, 0.045 * 1.2)
    assert np.isclose(_ratio_of_ratios(g, "leavers"), 1.2)


def test_diff_in_diff_on_rates():
    g = groups(0.001, 0.001, 0.001, 0.006)
    assert np.isclose(_diff_in_diff(g, "leavers"), 0.005)


def test_planted_effects_are_recovered(results):
    p = results.pilot
    assert p.churn_ratio.covers(c.TRUE_PILOT_CHURN_RATIO)
    assert p.join_ratio.covers(c.TRUE_PILOT_JOIN_RATIO)
    assert p.extra_downgrade.covers(c.TRUE_PILOT_DOWNGRADE)
    assert p.churn_ratio.low > 1.0  # the rise in churn is real


def test_placebo_finds_nothing(results):
    assert results.pilot.placebo_churn_ratio.covers(1.0)


def test_naive_comparison_is_biased_by_the_market_shock(results):
    p = results.pilot
    assert results.naive_ratio > p.churn_ratio.point + 0.05
    assert p.churn_after[1] > p.churn_before[1] * 1.05  # churn rose at centres that kept £36 too
    assert np.isclose(naive_before_after(results.panel), results.naive_ratio)


def test_elasticities_follow_from_the_ratios(results):
    p = results.pilot
    assert np.isclose(p.price_change, 3 / 36)
    assert np.isclose(p.churn_elasticity.point, (p.churn_ratio.point - 1) * 12)
    assert p.churn_elasticity.low < p.churn_elasticity.point < p.churn_elasticity.high


def test_pilot_window_is_twelve_months(results):
    post = results.panel[results.panel["post"]]["month"].unique()
    assert len(post) == 12 and min(post) == pd.Period(c.PILOT_START, "M")

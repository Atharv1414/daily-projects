from dataclasses import replace

import numpy as np
import pytest

from leisure_membership_pricing import config as c
from leisure_membership_pricing import scenarios as s


def option(code):
    return next(o for o in c.OPTIONS if o.code == code)


def test_option_prices(results):
    today = results.base.prices
    b = s.option_prices(option("B"), today)
    assert all(b[(ce.name, "standard")] == 39.0 for ce in c.CENTRES)
    d = s.option_prices(option("D"), today)
    assert d[("Hollinsby", "standard")] == 38.0  # 36 * 1.05 = 37.80 -> nearest 50p
    assert d[("Wexcombe", "standard")] == 41.0  # 39 * 1.05 = 40.95
    assert d[("Hollinsby", "premium")] == 50.5
    assert d[("Hollinsby", "concession")] == 18.0  # frozen
    assert s.option_prices(option("C"), today)[("Hollinsby", "concession")] == 19.0
    e = s.option_prices(option("E"), today)
    assert e[("Stanbury Cross", "standard")] == 41.0 and e[("Hollinsby", "standard")] == 38.0


def test_hold_with_no_churn_or_joins_is_price_times_members(results):
    base = replace(
        results.base,
        churn={k: 0.0 for k in results.base.churn},
        joiners={k: 0.0 for k in results.base.joiners},
        downgrade={k: 0.0 for k in results.base.downgrade},
    )
    p = s.project(option("A"), base, results.elasticities, results.rates, months=12)
    expected = 12 * sum(results.base.prices[k] * n for k, n in base.stock.items())
    assert np.isclose(p.income, expected)
    assert np.isclose(p.members_end, sum(base.stock.values()))


def test_zero_elasticity_means_price_rises_are_pure_gain(results):
    el = s.Elasticities(0.0, 0.0, 0.0)
    a = s.project(option("A"), results.base, el, results.rates)
    b = s.project(option("B"), results.base, el, results.rates)
    assert b.income > a.income
    assert np.isclose(b.members_end, a.members_end)


def test_tier_changes_keep_members_in_the_trust(results):
    base = replace(
        results.base,
        churn={k: 0.0 for k in results.base.churn},
        joiners={k: 0.0 for k in results.base.joiners},
    )
    p = s.project(option("E"), base, results.elasticities, results.rates)
    assert np.isclose(p.members_end, sum(base.stock.values()))
    std = sum(n for (_, t), n in p.end_stock.items() if t == "standard")
    assert std < sum(n for (_, t), n in base.stock.items() if t == "standard")


def test_criteria_and_recommendation(results):
    by = {a.projection.option.code: a for a in results.appraisals}
    assert by["A"].extra_income == 0 and not by["A"].closes_gap
    assert by["C"].closes_gap and not by["C"].concessions_ok
    assert by["D"].closes_gap and not by["D"].peak_ok
    assert by["E"].fails == ["crowding"]
    assert results.recommended is None  # a near miss is not a pass
    assert results.focus is by["E"]  # one miss, like D, but more income


def test_recommend_picks_the_highest_income_that_passes(results):
    passing = [replace(a, closes_gap=True, peak_ok=True, concessions_ok=True) for a in results.appraisals]
    assert s.recommend(passing).extra_income == max(a.extra_income for a in passing)


def test_projection_counts_members_the_way_the_panel_does(results):
    """Month 1 is active members plus that month's joiners, like every month in the panel."""
    b = results.base
    first = s.project(option("A"), b, results.elasticities, results.rates, months=1)
    assert np.isclose(first.members_end, sum(b.stock.values()) + sum(b.joiners.values()))
    p = results.panel
    june = p[p["month"] == p["month"].max()]
    exits = june["leavers"].sum() + june["downgrades"].sum()
    moved_in = june["downgrades"].sum()  # their Off-Peak spell opens next month
    assert june["members"].sum() - exits + moved_in == sum(b.stock.values())


def test_stress_covers_both_ends_of_every_assumption(results):
    st = results.stress
    assert len(st) == 8 and (st.groupby("assumption").size() == 2).all()
    assert (st["fails"].str.contains("crowding") == (st["peak"] > c.MAX_PEAK_UTILISATION)).all()
    assert (st["fails"].str.contains("gap") == (st["extra_income"] < c.FUNDING_GAP)).all()


def test_recommend_returns_none_when_nothing_passes(results):
    failing = [replace(a, peak_ok=False) for a in results.appraisals]
    assert s.recommend(failing) is None


def test_break_even_really_breaks_even(results):
    o = results.focus.projection.option
    el = replace(results.elasticities, churn=results.break_even)
    assert abs(s.extra_income(o, results.base, el, results.rates)) < 500
    assert results.break_even > results.pilot.churn_elasticity.high


@pytest.mark.parametrize("column", ["low", "high"])
def test_tornado_brackets_the_central_estimate(results, column):
    t = results.tornado
    assert (t["low"] <= t["centre"] + 1e-6).all() and (t["high"] >= t["centre"] - 1e-6).all()
    assert t[column].notna().all()
    assert t["span"].is_monotonic_increasing  # widest bar last

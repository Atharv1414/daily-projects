from dataclasses import replace

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from new_starter_onboarding_case import artefacts, finance
from new_starter_onboarding_case.config import Finance


def _flows(nets):
    df = pd.DataFrame({"year": range(len(nets)), "net": nets})
    df["discounted"] = df["net"] / 1.08 ** df["year"]
    df["cumulative"] = df["net"].cumsum()
    return df


def test_irr_npv_and_payback_on_a_known_stream():
    flows = _flows([-100.0, 60.0, 60.0])
    assert finance.irr(flows) == pytest.approx(0.1307, abs=1e-4)
    assert finance.npv(flows) == pytest.approx(-100 + 60 / 1.08 + 60 / 1.08**2)
    assert finance.payback_months(flows) == pytest.approx(12 + 40 / 60 * 12)
    assert finance.irr(_flows([-100.0, -1.0])) is None
    assert finance.payback_months(_flows([-100.0, 10.0])) is None


@settings(max_examples=40, deadline=None)
@given(st.floats(0.1, 1.0))
def test_npv_rises_with_benefit_realisation(results, share):
    p = results.per_hire
    lower = finance.npv(finance.cash_flows(p, Finance(benefit_realisation=share * 0.9)))
    higher = finance.npv(finance.cash_flows(p, Finance(benefit_realisation=share)))
    assert higher > lower


def test_cash_flows_follow_the_ramp_and_costs(results):
    f = Finance()
    flows = finance.cash_flows(results.per_hire, f)
    assert flows.loc[0, "cost"] == f.implementation + f.change_and_training + f.internal_team
    assert flows.loc[1, "benefit"] == pytest.approx(flows.loc[3, "benefit"] * f.ramp[0])
    assert len(flows) == f.years + 1


def test_cash_only_case_excludes_hr_time(results):
    assert finance.npv(results.cash_flows) < finance.npv(results.flows)
    zero = finance.annual_benefit(results.per_hire, replace(Finance(), hr_admin_hour_cost=0))
    assert zero["HR admin time released"] == 0


def test_tornado_is_sorted_and_scenarios_are_ordered(results):
    t = results.tornado
    assert t["range"].is_monotonic_decreasing
    s = results.scenarios.set_index("scenario")["npv"]
    assert s["Pessimistic"] < s["Base"] < s["Optimistic"]


def test_monte_carlo_is_reproducible(results):
    a = finance.monte_carlo(results.per_hire, Finance(), draws=50, seed=1)
    b = finance.monte_carlo(results.per_hire, Finance(), draws=50, seed=1)
    assert (a == b).all()


def test_raci_has_exactly_one_accountable_per_activity():
    for activity, cells in artefacts.raci_rows():
        assert len(cells) == len(artefacts.RACI_ROLES), activity
        assert cells.count("A") == 1, activity
        assert "R" in cells, activity


def test_backlog_has_musts_first_and_gherkin_everywhere():
    order = {"Must": 0, "Should": 1, "Could": 2, "Won't (this phase)": 3}
    ranks = [order[s.priority] for s in artefacts.BACKLOG]
    assert ranks == sorted(ranks)
    for s in artefacts.BACKLOG:
        assert "Scenario:" in s.gherkin and "Then" in s.gherkin, s.id


def test_risk_ratings():
    r = artefacts.Risk("X", "x", 4, 3, "m", "o")
    assert (r.score, r.rating) == (12, "High")
    assert artefacts.Risk("Y", "y", 2, 2, "m", "o").rating == "Low"

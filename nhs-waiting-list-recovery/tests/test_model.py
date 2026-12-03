import numpy as np
import pytest

from rtt_recovery import data as D
from rtt_recovery import model as M


def flat_plan(months=6, inflow=100.0, exits=100.0):
    ms = M.months_between("2026-09", M.next_month("2026-09", months))
    return M.Plan(ms, [inflow] * months, [exits] * months)


def test_simulation_conserves_patients():
    start = np.full(D.WEEKS, 10.0)
    plan = flat_plan(inflow=200.0, exits=150.0)
    r = M.simulate(start, plan, np.full(D.WEEKS, 0.05), stay=0.8)
    # each month: + referrals * stay joins; exits - referrals * (1 - stay) leaves those already waiting
    expected = start.sum() + 6 * (200 * 0.8 - (150 - 200 * 0.2))
    assert r.waiting[-1] == pytest.approx(expected)


def test_no_exits_means_everyone_ages():
    start = np.zeros(D.WEEKS)
    start[0] = 100
    plan = M.Plan(["2026-10"], [0.0], [0.0])
    r = M.simulate(start, plan, np.full(D.WEEKS, 0.05))
    assert r.stock[4] == pytest.approx(100)  # October has 31 days: about 4 weekly steps
    assert r.pct_18[0] == 1.0


def test_more_activity_raises_the_18_week_share():
    lo, hi = M.run(M.Scenario(0.0)), M.run(M.Scenario(0.04))
    assert hi.at("2027-03")["pct_18"] > lo.at("2027-03")["pct_18"]
    assert hi.at("2027-03")["waiting"] < lo.at("2027-03")["waiting"]


def test_focus_changes_who_is_treated():
    breach = M.run(M.Scenario(0.04, "about_to_breach")).at("2027-03")
    longest = M.run(M.Scenario(0.04, "longest_first")).at("2027-03")
    assert longest["over_52"] < breach["over_52"]


def test_validation_and_demand_levers_move_the_right_way():
    base = M.run().at("2027-03")["pct_18"]
    assert M.run(M.Scenario(validation=0.03)).at("2027-03")["pct_18"] > base
    assert M.run(M.Scenario(demand_change=-0.03)).at("2027-03")["pct_18"] > base
    assert M.run(M.Scenario(demand_change=0.03)).at("2027-03")["pct_18"] < base


def test_bad_focus_rejected():
    with pytest.raises(ValueError):
        M.Scenario(focus="anyone")


def test_required_activity_reaches_target():
    need = M.required_activity("as_today")
    assert 0 < need < 0.2
    assert M.run(M.Scenario(need)).at("2027-03")["pct_18"] >= 0.70
    assert M.run(M.Scenario(need - 0.002)).at("2027-03")["pct_18"] < 0.70
    assert M.required_activity("about_to_breach") < need


def test_band_survival_recovers_a_known_exit_rate():
    """Age a synthetic list a month at a known weekly exit rate; the estimate must recover it."""
    rate = 0.04
    a = np.full(D.WEEKS, 1000.0)
    steps = 4
    b = a.copy()
    for _ in range(steps):
        b = b * (1 - rate)
        b = np.concatenate([[0.0], b[:-1]])
    s = M.band_survival(a, b, steps)
    weekly = 1 - s[1:15] ** (1 / steps)
    assert weekly == pytest.approx(np.full(14, rate), abs=1e-9)


def test_backtests_are_close_in_normal_months():
    for start in ("2025-06", "2026-03"):
        assert M.backtest(start).mae_pp < 1.0
    # The model does not foresee the March 2026 target push; the documented under-call must stay visible.
    assert M.backtest("2025-12").end_error_pp < -2.0


def test_forecast_plan_uses_same_month_last_year():
    p = M.forecast_plan("2027-03")
    n = D.national()
    assert p.months[0] == "2026-10"
    assert p.inflow[0] == pytest.approx(n.loc["2025-10", "new_periods"] * M.growth("new_periods"))
    long = M.forecast_plan("2029-03")
    assert len(long.months) == 30 and all(v > 0 for v in long.exits)

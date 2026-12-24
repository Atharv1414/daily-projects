import numpy as np
import pytest

from energy_failure_demand_case import config as c
from energy_failure_demand_case import finance as f

OPTION = {o.id: o for o in c.OPTIONS}


def test_npv_irr_and_payback_on_known_flows():
    flows = np.array([-100.0, 60.0, 60.0])
    assert f.npv(flows, 0.1) == pytest.approx(4.132, abs=0.001)
    assert f.irr(flows) == pytest.approx(0.1307, abs=0.0001)
    assert f.payback_months(flows) == pytest.approx(20)


def test_flows_that_never_pay():
    flows = np.array([-100.0, 10.0, 10.0])
    assert f.payback_months(flows) is None
    assert f.irr(np.array([-100.0, -5.0, -5.0])) is None


def test_no_effect_means_the_work_is_unchanged(results):
    work, long = f.outcome(results.base, f.Effects({}), 1.0)
    assert work == pytest.approx(1)
    assert long == pytest.approx(1)


def test_preventing_everything_leaves_no_work(results):
    work, long = f.outcome(results.base, f.Effects({r.id: 1.0 for r in c.REASONS}), 1.0)
    assert work == pytest.approx(0)
    assert long == pytest.approx(0)


def test_fewer_repeats_save_less_work_than_it_sounds(results):
    work, _ = f.outcome(results.base, f.Effects({}, repeats=0.75), 1.0)
    assert 0.85 < work < 1
    slower, _ = f.outcome(results.base, f.Effects({}, repeats=0.75, minutes=1.07), 1.0)
    assert slower == pytest.approx(work * 1.07)


def test_savings_cannot_outrun_people_leaving(results):
    option = OPTION["fix"]
    everything = f.Effects({r.id: 0.55 for r in c.REASONS})
    case = f.cash_flows(option, results.base, everything)
    can_leave = [results.base.staff * (1 - (1 - c.ATTRITION) ** (y - 0.5)) for y in range(1, 6)]
    assert (case.staff_released <= np.array(can_leave) + 1e-9).all()
    assert case.staff_released[0] == pytest.approx(can_leave[0])


def test_single_numbers_and_arrays_agree(results):
    option = OPTION["both"]
    one = f.cash_flows(option, results.base, f.likely_effects(option, results.base)).npv
    e = f.likely_effects(option, results.base)
    many = f.Effects(
        {k: np.full(4, v) for k, v in e.prevented.items()},
        np.full(4, e.repeats),
        np.full(4, e.minutes),
    )
    np.testing.assert_allclose(
        f.cash_flows(option, results.base, many, np.ones(4), np.ones(4)).npv, one
    )


def test_stronger_effects_are_worth_more(results):
    option = OPTION["fix"]
    values = [
        f.cash_flows(option, results.base, f.likely_effects(option, results.base, s)).npv
        for s in (0, 0.5, 1)
    ]
    assert values == sorted(values)
    assert values[0] < 0


def test_break_even_really_breaks_even(results):
    strength = results.break_even
    option = results.recommended
    assert strength is not None
    assert f.cash_flows(
        option, results.base, f.likely_effects(option, results.base, strength)
    ).npv == pytest.approx(0, abs=500)


def test_the_shortcut_flatters_the_fix(results):
    assert results.shortcut["fix"] > results.options.loc["fix", "npv"]


def test_monte_carlo_is_repeatable_and_uses_shared_worlds(results):
    again = f.monte_carlo(results.base, 1500)
    assert results.risk.npvs.equals(again.npvs)
    # B and D share their fixes, so they rise and fall together.
    assert results.risk.npvs["fix"].corr(results.risk.npvs["both"]) > 0.8


def test_chances_make_sense(results):
    table = results.risk.table
    assert (table["p5"] <= table["p50"]).all() and (table["p50"] <= table["p95"]).all()
    assert table["best"].sum() <= 1 + 1e-9
    assert results.risk.beats("fix", "both") + results.risk.beats("both", "fix") == pytest.approx(1)


def test_tornado_is_widest_first(results):
    widths = (results.tornado["high"] - results.tornado["low"]).abs()
    assert widths.is_monotonic_decreasing

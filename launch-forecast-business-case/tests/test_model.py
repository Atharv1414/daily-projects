from __future__ import annotations

import warnings
from dataclasses import replace

import numpy as np
import pytest

from launch_forecast import model as M
from launch_forecast import report, workbook


def test_uptake_curve_shape():
    assert M.uptake(-1, 5) == 0
    assert M.uptake(0, 5) == 0
    assert M.uptake(2.5, 5) == pytest.approx(0.5)
    assert M.uptake(5, 5) == 1
    assert M.uptake(9, 5) == 1
    xs = [M.uptake(x / 10, 5) for x in range(0, 60)]
    assert all(b >= a for a, b in zip(xs, xs[1:], strict=False))  # never falls


def test_funnel():
    base = M.Inputs()
    assert M.addressable(base, 100_000) == pytest.approx(100_000 * 0.60 * 0.85 * 0.30 * 0.70)
    uk = sum(m.people_with_epilepsy for k, m in base.markets.items() if k != "Ireland")
    assert uk == 604_000  # about 600,000 people with epilepsy in the UK


def test_no_patients_before_a_market_opens():
    f = M.forecast(M.Inputs())
    # Ireland opens at month 18 (mid-2028), England at month 6 (mid-2027): both contribute from that year.
    assert f.patients["Ireland"][0] == 0
    assert 0 < f.patients["Ireland"][1] < f.patients["Ireland"][2]
    assert f.patients["England"][0] > 0


def test_loss_of_exclusivity_cuts_revenue_not_patients():
    base = M.Inputs()
    f = M.forecast(base)
    i = M.YEARS.index(base.loe_year)
    assert sum(f.revenue[m][i] for m in f.revenue) == pytest.approx(
        sum(f.revenue[m][i - 1] for m in f.revenue) * (1 - base.loe_price_drop), rel=0.02
    )
    assert sum(f.patients[m][i] for m in f.patients) >= sum(f.patients[m][i - 1] for m in f.patients) - 1e-9


def test_ireland_revenue_converted_from_euros():
    base = M.Inputs()
    f = M.forecast(base)
    i = 4
    expected = f.patients["Ireland"][i] * base.annual_cost_eur * base.gbp_per_eur * base.persistence
    assert f.revenue["Ireland"][i] == pytest.approx(expected)


def test_npv_matches_a_hand_calculation():
    base = M.Inputs()
    f = M.forecast(base)
    npv = -base.pre_launch_investment + sum(x / 1.08 ** (k + 1) for k, x in enumerate(f.pnl["Net cash flow"]))
    assert f.npv == pytest.approx(npv)
    assert f.pnl["Net cash flow"] == pytest.approx(
        [sum(v[k] for name, v in f.pnl.items() if name != "Net cash flow") for k in range(len(M.YEARS))]
    )


def test_scenarios_are_ordered_and_the_story_holds():
    npv = {k: M.forecast(v).npv for k, v in M.SCENARIOS.items()}
    assert npv["Low"] < 0 < npv["Base"] < npv["High"]
    assert M.forecast(M.SCENARIOS["Base"]).payback_year == 2031


def test_tornado_and_break_even():
    rows = M.tornado()
    assert rows[0][0] == "Peak share of addressable patients"  # the biggest driver
    be = M.break_even_peak_share()
    assert M.forecast(replace(M.Inputs(), peak_share=be)).npv == pytest.approx(0, abs=1)
    assert 0.03 < be < M.Inputs().peak_share


def test_monte_carlo_is_reproducible_and_sensible():
    a, b = M.monte_carlo(500, seed=3), M.monte_carlo(500, seed=3)
    assert np.array_equal(a, b)
    assert np.percentile(a, 10) < M.forecast(M.Inputs()).npv < np.percentile(a, 90)


def test_irr():
    assert M.irr([-100, 110]) == pytest.approx(0.10, abs=1e-6)
    assert M.irr([100, 100]) is None


@pytest.mark.parametrize("number,name", [(1, "Low"), (2, "Base"), (3, "High")])
def test_excel_model_matches_python(tmp_path, number, name):
    formulas = pytest.importorskip("formulas")
    path = workbook.build(tmp_path / f"m{number}.xlsx", scenario=number)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sol = formulas.ExcelModel().loads(str(path)).finish().calculate()
    val = {
        str(k).split("]")[1].upper(): v.value[0][0] for k, v in sol.items() if hasattr(v, "value") and ":" not in str(k)
    }
    cell = lambda key: val["P&L'!" + workbook.RESULT_CELLS[key]]  # noqa: E731
    f = M.forecast(M.SCENARIOS[name])
    assert cell("scenario") == name
    assert cell("npv") == pytest.approx(f.npv, rel=1e-9)
    assert cell("peak_revenue") == pytest.approx(f.peak_revenue, rel=1e-9)
    peak_patients = max(sum(f.patients[m][k] for m in f.patients) for k in range(len(M.YEARS)))
    assert cell("peak_patients") == pytest.approx(peak_patients, rel=1e-9)
    assert cell("payback") == (f.payback_year or "Not within 10 years")


def test_reports(tmp_path):
    mc = M.monte_carlo(300)
    paths = report.charts(tmp_path, mc)
    assert [p.name for p in paths] == ["funnel.png", "revenue.png", "tornado.png", "monte_carlo.png"]
    case = report.business_case(mc)
    assert "## Recommendation" in case and "nan" not in case.lower()
    assert f"£{M.forecast(M.Inputs()).npv / 1e6:.1f}m" in case

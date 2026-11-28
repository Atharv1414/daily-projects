from __future__ import annotations

import warnings

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from openpyxl import load_workbook

from commercial_pack import analysis as A
from commercial_pack import data, pack


@pytest.fixture(scope="module")
def ds():
    return data.generate()


@pytest.fixture(scope="module")
def prepared(ds):
    return A.prepare(ds, 10)


def test_cleaning_finds_and_logs_every_planted_problem(ds):
    clean, issues = A.clean(ds.actuals)
    found = {i.check: i.rows for i in issues}
    assert found == {
        "Territory codes in the wrong case": 1,
        "Unknown territory codes": 0,
        "Exact duplicate rows": 2,
        "Negative units (returns)": 1,
    }
    assert set(clean["territory"]) == set(data.TERRITORIES)
    assert not clean.duplicated(A.KEYS).any()


def test_returns_reduce_sales_rather_than_being_dropped(ds):
    raw = ds.actuals
    clean, _ = A.clean(raw)
    dedup = raw.assign(territory=raw["territory"].str.upper()).drop_duplicates()
    assert clean["sales_local"].sum() == pytest.approx(dedup["sales_local"].sum())


def test_ireland_converted_at_actual_rates_and_budget_at_budget_rate(prepared, ds):
    act, bud, _, _ = prepared
    irl = act[act["territory"] == "IRL"]
    rate = irl["month"].map(data.ACTUAL_FX)
    assert irl["sales_gbp"].sum() == pytest.approx((irl["sales_local"] * rate).sum())
    assert irl["sales_gbp_cc"].sum() == pytest.approx(irl["sales_local"].sum() * data.BUDGET_FX)
    gb = act[act["territory"] != "IRL"]
    assert (gb["sales_gbp"] == gb["sales_local"]).all()


def test_bridge_adds_up_exactly(prepared):
    act, bud, _, _ = prepared
    for by in (None, ["territory"]):
        br = A.bridge(act, bud, by)
        assert br["check"].abs().max() < 1e-6
    total = A.bridge(act, bud).sum()
    assert total["actual"] - total["budget"] == pytest.approx(act["sales_gbp"].sum() - bud["sales_gbp"].sum())


def test_bridge_finds_the_planted_stories(prepared):
    act, bud, _, _ = prepared
    br = A.bridge(act, bud)
    assert br.loc["Brand N", "volume"] > 1_000_000  # volume beat
    assert br.loc["Brand B", "mix"] < -500_000  # shift to the small pack
    assert br.loc["Brand I", "mix"] == 0  # one pack: no mix effect possible
    tb = A.bridge(act, bud, ["territory"])
    assert tb.loc[("SCO", "Brand I"), "volume"] < -250_000  # late reimbursement
    assert tb.loc["IRL", "price"].sum() < 0  # July price cut
    assert tb.drop(index="IRL", level="territory")["fx"].abs().max() == 0  # FX only where there is EUR


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(st.integers(0, 500), st.floats(1, 200), st.integers(0, 500), st.floats(1, 200)),
        min_size=1,
        max_size=4,
    ),
    st.floats(0.7, 1.0),
)
def test_bridge_always_reconciles(packs, rate):
    """Any units and prices, any FX rate: volume + mix + price + FX = actual - budget."""
    act, bud = [], []
    for k, (ua, pa, ub, pb) in enumerate(packs):
        if ub == 0:
            ub = 1
        act.append(
            {
                "territory": "IRL",
                "brand": "X",
                "pack": f"p{k}",
                "units": ua,
                "sales_gbp": ua * pa * rate,
                "sales_gbp_cc": ua * pa * 0.85,
            }
        )
        bud.append({"territory": "IRL", "brand": "X", "pack": f"p{k}", "units": ub, "sales_gbp": ub * pb * 0.85})
    br = A.bridge(pd.DataFrame(act), pd.DataFrame(bud))
    assert abs(br["check"].iloc[0]) < 1e-6 * max(1.0, br["actual"].abs().iloc[0])


def test_rag_thresholds():
    assert [A.rag(x) for x in (1.2, 1.0, 0.99, 0.95, 0.949)] == ["Green", "Green", "Amber", "Amber", "Red"]


def test_summary_rag_and_story(prepared):
    act, bud, py, _ = prepared
    terr = A.summary(act, bud, py, ["territory"])
    assert terr.loc["SCO", "rag"] == "Red"
    assert terr["pct_budget"].idxmin() == "SCO"
    brands = A.summary(act, bud, py, ["brand"])
    assert brands.loc["Brand N", "rag"] == "Green"


def test_commentary_numbers_come_from_the_data(ds):
    text = pack.commentary(ds, 10)
    act, bud, py, _ = A.prepare(ds, 10)
    h = A.headline(act, bud, py)
    assert f"£{h['actual'] / 1e6:.1f}m" in text
    assert f"{h['pct_budget']:.1%} of budget" in text
    assert "Scotland is the weakest" in text
    assert "nan" not in text.lower()


def test_workbook_formulas_match_the_analysis(ds, prepared, tmp_path):
    formulas = pytest.importorskip("formulas")
    path = pack.workbook(ds, 10, tmp_path / "pack.xlsx")
    wb = load_workbook(path)
    assert wb.sheetnames == ["Cover", "Brands", "Territories", "Bridge", "Monthly", "Data issues", "Data"]
    assert wb["Brands"]["B5"].value.startswith("=SUMIFS(")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sol = formulas.ExcelModel().loads(str(path)).finish().calculate()
    val = {
        str(k).split("]")[1].upper(): v.value[0][0] for k, v in sol.items() if hasattr(v, "value") and ":" not in str(k)
    }
    act, bud, py, _ = prepared
    h = A.headline(act, bud, py)
    assert val["COVER'!B4"] == pytest.approx(h["actual"], abs=5)  # pence of rounding across rows
    assert val["COVER'!B5"] == pytest.approx(h["budget"], abs=5)
    assert val["COVER'!B9"] == A.rag(h["pct_budget"])
    brands = A.summary(act, bud, py, ["brand"])
    for i, brand in enumerate(sorted(brands.index), start=5):
        assert val[f"BRANDS'!B{i}"] == pytest.approx(brands.loc[brand, "actual"], abs=5)
        assert val[f"BRANDS'!H{i}"] == brands.loc[brand, "rag"]
        assert abs(val[f"BRIDGE'!I{i}"]) <= 1  # bridge rebuilds actual to the pound
    terr = A.summary(act, bud, py, ["territory"])
    for i, t in enumerate(data.TERRITORIES, start=5):
        assert val[f"TERRITORIES'!H{i}"] == terr.loc[t, "rag"]


def test_charts_are_written(ds, tmp_path):
    paths = pack.charts(ds, 10, tmp_path)
    assert [p.name for p in paths] == ["bridge.png", "territories.png", "monthly.png"]
    assert all(p.stat().st_size > 15_000 for p in paths)

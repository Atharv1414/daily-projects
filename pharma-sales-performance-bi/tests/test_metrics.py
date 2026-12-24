import pytest

from pharma_sales_bi import metrics
from pharma_sales_bi.data_generator import generate
from pharma_sales_bi.warehouse import build_warehouse


def _pandas_ytd(data):
    df = data.sales.merge(data.accounts, on="account_key").merge(data.regions, on="region_key")
    df["year"], df["month"] = df["month_key"] // 100, df["month_key"] % 100
    return df[df["month"] <= 11]


def test_region_net_sales_match_independent_pandas(con, data):
    df = _pandas_ytd(data)
    expected = df[df["year"] == 2026].groupby("region_name")["net_sales"].sum()
    got = metrics.region_scorecard(con).set_index("region_name")["net_sales_ytd"].astype(float)
    assert got.sort_index().round(0).tolist() == expected.sort_index().round(0).tolist()


def test_market_share_matches_pandas(con, data):
    cy = data.market_units[data.market_units["month_key"] // 100 == 2026]
    own = cy[cy["product_key"] == 1]["units"].sum()
    assert metrics.national_kpis(con).market_share == pytest.approx(own / cy["units"].sum(), rel=1e-9)


def test_target_attainment_definition(con, data):
    k = metrics.national_kpis(con)
    target = data.targets["target_net_sales"].sum()
    net = data.sales[data.sales["month_key"] // 100 == 2026]["net_sales"].sum()
    assert k.target_attainment == pytest.approx(net / target)


def test_penetration_uses_latest_month(con, data):
    last = data.patients[data.patients["month_key"] == data.patients["month_key"].max()]
    expected = last["active_patients"].sum() / last["eligible_patients"].sum()
    assert metrics.national_kpis(con).penetration == pytest.approx(expected)


def test_net_patient_adds_add_up(con):
    r = metrics.region_scorecard(con)
    assert (r["net_patient_adds"] == r["new_starts_ytd"] - r["stops_ytd"]).all()


def test_segment_shares_sum_to_one(con):
    s = metrics.segment_summary(con)
    for col in ("share_of_eligible", "share_of_starts", "share_of_calls"):
        assert s[col].sum() == pytest.approx(1, abs=1e-3)


def test_planted_patterns_are_found(con):
    r = metrics.region_scorecard(con).set_index("region_name")
    assert r["target_attainment"].idxmin() == "London"
    assert r["target_attainment"].idxmax() == "North East & Yorkshire"
    assert r["calls_per_eligible_patient"].idxmax() == "Midlands"
    assert r["penetration"].idxmin() == "Midlands"
    a = metrics.account_scorecard(con)
    assert a.sort_values("net_patient_adds").iloc[0]["region_name"] == "South West"
    s = metrics.segment_summary(con).set_index("segment")
    assert s.loc["District general", "share_of_starts"] < s.loc["District general", "share_of_eligible"] / 2


def test_monthly_trend_yoy_and_rolling(con):
    t = metrics.monthly_trend(con)
    assert len(t) == 23
    assert t["net_sales_yoy"].iloc[:12].isna().all() and t["net_sales_yoy"].iloc[12:].notna().all()
    first3 = t.iloc[:3]
    assert t["market_share_3m"].iloc[2] == pytest.approx(
        first3["units"].sum() / first3["class_units"].sum(), abs=1e-4
    )


def test_findings_mention_numbers(con):
    f = metrics.findings(con)
    assert len(f) == 6
    assert "London" in f[1] and "Midlands" in f[3]


def test_change_wording_matches_the_figures():
    assert metrics._change(0.385, 0.337, ".1%") == "fell from 38.5% to 33.7%"
    assert metrics._change(4, 9, ".0f") == "rose from 4 to 9"
    assert metrics._change(7.1, 6.9, ".0f") == "held at 7"


def test_findings_follow_the_data_on_another_seed():
    con = build_warehouse(generate(seed=7))
    text = metrics.findings(con)[1]
    con.close()
    assert "new starts per month rose from 4 to 9" in text

"""Tests for the SQL layer, sensitivity, forecast, data-quality checks and the dashboard."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gta6_launch import attention as A
from gta6_launch import dashboard, quality, sensitivity, warehouse
from gta6_launch import forecast as FC
from gta6_launch import market as K
from gta6_launch import money as M
from gta6_launch.assumptions import ASSUMPTIONS, CREATOR_SHARE, SCENARIOS, scenario
from gta6_launch.facts import FACTS

# ---------------- SQL matches pandas ----------------


@pytest.fixture(scope="module")
def sql():
    return warehouse.run_all()


def test_sql_tables_are_long_and_complete():
    con = warehouse.connect()
    assert con.execute("select count(*) from en_articles").fetchone()[0] == 122 * 4
    assert con.execute("select count(distinct lang) from gta6_languages").fetchone()[0] == 10
    assert con.execute("select count(distinct symbol) from prices").fetchone()[0] == 3


def test_sql_spikes_match_pandas(sql):
    py = A.spikes(A.load("wiki_en_articles"))
    q = sql["attention_spikes"].set_index("article")
    for col in ("baseline", "peak", "multiple", "excess"):
        np.testing.assert_allclose(q[col].astype(float), py.loc[q.index, col].astype(float), rtol=1e-9)
    assert (pd.to_datetime(q["peak_date"]) == pd.to_datetime(py.loc[q.index, "peak_date"])).all()


def test_sql_benchmarks_match_pandas(sql):
    py = A.benchmarks().set_index("game")
    q = sql["launch_benchmarks"].set_index("game")
    for col in ("baseline", "peak", "multiple", "launch_week_views", "day11_vs_peak"):
        np.testing.assert_allclose(q[col].astype(float), py.loc[q.index, col].astype(float), rtol=1e-9)
    assert q.loc["Grand Theft Auto VI", "launch_week_rank"] == 1


def test_sql_languages_match_pandas(sql):
    py = A.language_table(A.load("wiki_gta6_languages"))
    q = sql["language_spread"].set_index("lang")
    for col in ("multiple", "share_of_launch_day"):
        np.testing.assert_allclose(q[col], py.loc[q.index, col].astype(float), rtol=1e-9)
    assert q["share_of_launch_day"].sum() == pytest.approx(1.0)


def test_sql_event_study_matches_python(sql):
    m, py, _ = K.study()
    q = sql["event_study"]
    assert q["beta"].iloc[0] == pytest.approx(m.beta, rel=1e-9)
    merged = q.merge(py, on="window", suffixes=("_sql", "_py"))
    assert len(merged) == len(py)
    np.testing.assert_allclose(merged["car_sql"], merged["car_py"], rtol=1e-9)
    np.testing.assert_allclose(merged["t_sql"], merged["t_py"], rtol=1e-9)


def test_unknown_query_rejected():
    with pytest.raises(ValueError):
        warehouse.query("drop_everything")


# ---------------- sensitivity ----------------


def test_tornado_take_two_covers_only_relevant_inputs():
    t = sensitivity.tornado("take_two")
    assert set(t["assumption"]) == {"tax_share", "digital_share", "platform_fee", "physical_keep"}
    assert (t["swing"].diff().dropna() <= 0).all()  # sorted, biggest first
    assert t["base"].iloc[0] == pytest.approx(M.split(scenario("base")).take_two)


def test_tornado_creators_is_led_by_twitch_rate():
    t = sensitivity.tornado("creators")
    assert t.iloc[0]["assumption"] == "rate_twitch"
    assert set(t["assumption"]) == {"rate_twitch", "rate_youtube", "rate_kick"}


# ---------------- forecast ----------------


def test_weekly_units_by_hand():
    w = FC.weekly_units(10, 0.5, 2.0)
    assert w == pytest.approx([10, 5, 2.5, 1.25, 0.625 * 2, 0.3125 * 2])


@pytest.mark.parametrize("name", SCENARIOS)
def test_quarter_adds_up(name):
    q = FC.quarter(name)
    assert q.total == pytest.approx(q.rest_of_take_two + q.day_one + q.tail)
    assert q.tail == pytest.approx(q.tail_units_m * M.split(scenario(name)).take_two_per_unit)


def test_forecast_scenarios_ordered_and_above_outlook():
    lo, base, hi = (FC.quarter(n) for n in SCENARIOS)
    assert lo.gta6_quarter < base.gta6_quarter < hi.gta6_quarter
    assert lo.vs_guide_high > 0  # the reconciliation gap exists even in the low case


def test_forecast_monte_carlo_reproducible():
    a, b = FC.monte_carlo(1000, seed=3), FC.monte_carlo(1000, seed=3)
    np.testing.assert_array_equal(a["total"], b["total"])
    assert FC.probability_above(np.array([1.0, 2.0, 3.0]), 1.5) == pytest.approx(2 / 3)


# ---------------- data quality ----------------


def test_all_quality_checks_pass_on_committed_data():
    df = quality.frame()
    assert df["passed"].all(), df[~df["passed"]].to_dict("records")


def test_quality_catches_a_renamed_page(monkeypatch):
    real = A.load

    def broken(name):
        df = real(name)
        if name == "benchmarks":
            df = df.copy()
            df.loc[df["game"] == "Elden Ring", "views"] = 15  # what a renamed page looks like
        return df

    monkeypatch.setattr(A, "load", broken)
    df = quality.frame()
    row = df[df["check"].str.contains("renamed")].iloc[0]
    assert not row.passed and "Elden Ring" in row.evidence


def test_quality_catches_a_bad_price_tick(monkeypatch):
    real = A.load

    def broken(name):
        df = real(name)
        if name == "prices":
            df = df.copy()
            df.iloc[50, 0] *= 1.5
        return df

    monkeypatch.setattr(A, "load", broken)
    df = quality.frame()
    assert not df[df["check"].str.contains("15%")].iloc[0].passed


# ---------------- dashboard ----------------


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    return dashboard.build(tmp_path_factory.mktemp("site") / "index.html").read_text(encoding="utf-8")


def test_dashboard_has_no_unfilled_markers(page):
    for marker in ("__DATA__", "__REPO__", "__BRIEFING__", "__XLSX__", "__LIVE__", "__GENERATED__", "/*__MODEL__*/"):
        assert marker not in page
    assert "/tree/main/gta6-launch-economics/blob" not in page  # links are built per target, not appended


def test_dashboard_links_point_at_real_paths(page):
    links = re.findall(r'href="(https://[^"]+)"', page)
    assert dashboard.BRIEFING in links and dashboard.XLSX in links and dashboard.REPO in links
    assert dashboard.LIVE in links  # canonical
    for path in ("docs/BRIEFING.md", "reports/gta6_launch_economics.xlsx"):
        assert (Path(__file__).resolve().parents[1] / path).exists()


def test_dashboard_embeds_valid_data(page):
    raw = re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1)
    d = json.loads(raw)
    assert d["facts"]["day1_retail"] == 3790
    assert set(d["assumptions"]) == set(ASSUMPTIONS)
    assert d["quality"]["failed"] == 0
    assert len(d["sources"]) == len(FACTS)
    assert all(s["url"].startswith("https://") for s in d["sources"])


def test_dashboard_loads_a_pinned_library(page):
    srcs = re.findall(r'<script src="([^"]+)"', page)
    assert srcs == ["https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@2.35.2/plotly-basic.min.js"]


NODE = shutil.which("node")


@pytest.mark.skipif(NODE is None, reason="Node.js not installed")
@pytest.mark.parametrize("name", SCENARIOS)
def test_dashboard_javascript_matches_python(name):
    """Run web/model.js in Node with the same inputs and compare every output with money.py."""
    p = scenario(name)
    facts = {k: f.value for k, f in FACTS.items()}
    ctx = {"hours": M.platform_hours(), "creatorShare": CREATOR_SHARE}
    a = ASSUMPTIONS["baseline_ex_gta6"]
    baseline = {"low": min(a.low, a.high), "high": max(a.low, a.high)}
    script = (
        dashboard.asset("model.js")
        + f"""
const M = module.exports;
const p = {json.dumps(p)}, f = {json.dumps(facts)}, ctx = {json.dumps(ctx)};
const s = M.split(p, f);
process.stdout.write(JSON.stringify({{
  split: s, streaming: M.streaming(p, f, ctx), guidance: M.guidance(s.takeTwo, f, {json.dumps(baseline)})
}}));
"""
    )
    out = json.loads(subprocess.run([NODE, "-e", script], capture_output=True, text=True, check=True).stdout)
    py_s, py_st = M.split(p), M.streaming(p)
    g = M.guidance_check(py_s.take_two)
    js = out["split"]
    assert js["takeTwo"] == pytest.approx(py_s.take_two)
    assert js["storeFees"] == pytest.approx(py_s.store_fees)
    assert js["boxedChannel"] == pytest.approx(py_s.boxed_channel)
    assert js["tax"] == pytest.approx(py_s.tax)
    assert js["units"] == pytest.approx(py_s.units_m)
    assert js["takeTwoPerUnit"] == pytest.approx(py_s.take_two_per_unit)
    st = out["streaming"]
    assert st["creatorsTotal"] == pytest.approx(py_st.creators_total)
    assert st["platformsTotal"] == pytest.approx(py_st.platforms_total)
    assert st["topStreamer"] == pytest.approx(py_st.top_streamer)
    assert st["mediaValue"] == pytest.approx(py_st.media_value)
    assert out["guidance"]["coverageLow"] == pytest.approx(g.coverage_low)
    assert out["guidance"]["coverageHigh"] == pytest.approx(g.coverage_high)


def test_committed_dashboard_and_quality_report_are_current(tmp_path):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    pattern = re.compile(r'(<script id="data" type="application/json">)(.*?)(</script>)', re.S)
    fresh = dashboard.build(tmp_path / "index.html").read_text(encoding="utf-8")
    committed = (root / "site" / "index.html").read_text(encoding="utf-8")
    # The page around the data must match exactly; the data must match to rounding (platforms differ in the last digit).
    assert pattern.sub("DATA", committed) == pattern.sub("DATA", fresh), "run `gta6-launch build`"
    a, b = (json.loads(pattern.search(t).group(2)) for t in (committed, fresh))
    _assert_close(a, b)
    assert (root / "docs" / "DATA_QUALITY.md").read_text(encoding="utf-8") == quality.markdown()


def _assert_close(a, b, path="data"):
    if isinstance(a, dict):
        assert a.keys() == b.keys(), path
        for k in a:
            _assert_close(a[k], b[k], f"{path}.{k}")
    elif isinstance(a, list):
        assert len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _assert_close(x, y, f"{path}[{i}]")
    elif isinstance(a, float) or isinstance(b, float):
        assert a == pytest.approx(b, rel=1e-6, abs=1e-9), path
    else:
        assert a == b, path

from __future__ import annotations

import re
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gta6_launch import attention as A
from gta6_launch import market as K
from gta6_launch import money as M
from gta6_launch import report, workbook
from gta6_launch.assumptions import ASSUMPTIONS, SCENARIOS, scenario
from gta6_launch.facts import FACTS, v

ROOT = Path(__file__).resolve().parents[1]


# ---------------- fact register and assumptions ----------------


def test_every_fact_is_graded_and_linked():
    for f in FACTS.values():
        assert f.grade in {"A", "B", "C"}, f.key
        assert f.url.startswith("https://"), f.key
        assert f.what and f.source, f.key


def test_headline_facts_match_the_sec_filings():
    assert v("day1_retail") == 3790
    assert v("prerelease_units") == 32.5
    assert (v("q3_guide_low"), v("q3_guide_high")) == (3350, 3500)
    assert FACTS["day1_retail"].grade == "A"
    # Take-Two said Jul-Sep 2026 Net Bookings fell 18%
    assert v("q2_fy27_bookings") / v("q2_fy26_bookings") - 1 == pytest.approx(-0.18, abs=0.005)


def test_platform_shares_from_streams_charts_add_to_one():
    assert sum(v(f"prelaunch_{p}_share") for p in M.PLATFORMS) == pytest.approx(1.0)


def test_assumptions_have_reasons_and_base_inside_range():
    for a in ASSUMPTIONS.values():
        assert len(a.why) > 40, a.key
        assert min(a.low, a.high) <= a.base <= max(a.low, a.high), a.key


def test_unknown_scenario_is_rejected():
    with pytest.raises(ValueError):
        scenario("optimistic")


# ---------------- the $3.79bn split ----------------


@pytest.mark.parametrize("name", SCENARIOS)
def test_split_adds_back_to_retail(name):
    s = M.split(scenario(name))
    assert sum(s.parts().values()) == pytest.approx(s.retail)
    assert all(x > 0 for x in s.parts().values())


def test_split_base_case_by_hand():
    s = M.split(scenario("base"))
    ex_tax = 3790 * (1 - 0.07)
    take_two = ex_tax * (0.78 * 0.70 + 0.22 * 0.60)
    assert s.take_two == pytest.approx(take_two)
    asp = (0.65 * 79.99 + 0.35 * 99.99) * 0.95
    assert s.asp == pytest.approx(asp)
    assert s.units_m == pytest.approx(ex_tax / asp)
    assert s.extra_day_one_units_m == pytest.approx(s.units_m - 32.5)


def test_scenarios_are_ordered():
    lo, base, hi = (M.split(scenario(n)) for n in SCENARIOS)
    assert lo.take_two < base.take_two < hi.take_two
    assert lo.units_m < base.units_m < hi.units_m


def test_higher_store_fee_means_less_for_take_two():
    p = scenario("base")
    assert M.split({**p, "platform_fee": 0.25}).take_two > M.split(p).take_two


def test_more_digital_sales_mean_more_for_take_two():
    # A digital sale keeps 70%; a boxed sale keeps 60%.
    p = scenario("base")
    assert M.split({**p, "digital_share": 0.9}).take_two > M.split(p).take_two


def test_guidance_check_uses_the_widest_honest_range():
    g = M.guidance_check(2000)
    assert g.implied_low == 3350 - 1760
    assert g.implied_high == 3500 - 1437
    assert g.coverage_low == pytest.approx(2000 / 2063)
    assert g.coverage_high == pytest.approx(2000 / 1590)


def test_day_one_exceeds_what_the_outlook_implied_in_every_scenario():
    for name in SCENARIOS:
        g = M.guidance_check(M.split(scenario(name)).take_two)
        assert g.coverage_low > 1.0


# ---------------- streamers ----------------


def test_platform_hours_add_to_the_measured_total():
    assert sum(M.platform_hours().values()) == pytest.approx(420)


def test_streaming_base_case_by_hand():
    st = M.streaming(scenario("base"))
    h = M.platform_hours()
    assert st.creators["twitch"] == pytest.approx(h["twitch"] * 0.04)
    # Twitch creators keep half, so the platform keeps the same amount
    assert st.platforms["twitch"] == pytest.approx(st.creators["twitch"])
    # Kick creators keep 90%: the platform keeps 1/9 of what creators get
    assert st.platforms["kick"] == pytest.approx(st.creators["kick"] / 9)
    assert st.media_value == pytest.approx(420 * 4 * 20 / 1000)
    assert st.top_streamer == pytest.approx(11.43 * (0.7 * 0.035 + 0.3 * 0.04))


def test_streamers_earn_under_two_cents_per_take_two_dollar_even_in_the_high_case():
    for name in SCENARIOS:
        assert M.summary(name)["creators_per_take_two_dollar"] < 0.02


def test_monte_carlo_is_reproducible_and_sensible():
    a, b = M.monte_carlo(2000, seed=1), M.monte_carlo(2000, seed=1)
    for k in a:
        np.testing.assert_array_equal(a[k], b[k])
    lo, hi = M.split(scenario("low")).take_two, M.split(scenario("high")).take_two
    assert lo <= a["take_two"].min() and a["take_two"].max() <= hi
    p = M.percentiles(a["creators"])
    assert p["p10"] < p["p50"] < p["p90"]


# ---------------- attention ----------------


def test_half_life_recovers_a_known_decay():
    t = np.arange(12)
    s = pd.Series(100 + 5000 * 0.5 ** (t / 3.0))
    assert A.half_life(s, 100) == pytest.approx(3.0, rel=1e-6)


def test_spike_on_synthetic_series():
    idx = pd.date_range("2026-10-01", "2026-11-30")
    s = pd.Series(1000.0, index=idx)
    s.loc["2026-11-19"] = 50_000
    sp = A.spike(s)
    assert sp.baseline == 1000 and sp.multiple == 50 and sp.peak_date == pd.Timestamp("2026-11-19")
    assert sp.excess == 49_000


def test_data_files_are_complete_daily_series():
    for name in ("wiki_en_articles", "wiki_gta6_languages"):
        df = A.load(name)
        assert (df.index == pd.date_range("2026-08-01", "2026-11-30")).all()
        assert (df >= 0).all().all()
    b = A.load("benchmarks")
    assert b.groupby("game").size().eq(42).all()


def test_real_launch_spike():
    sp = A.spikes(A.load("wiki_en_articles")).loc["Grand_Theft_Auto_VI"]
    assert sp.peak_date == pd.Timestamp("2026-11-19")
    assert sp.peak == 750_227
    assert 40 < sp.multiple < 50


def test_gta6_has_the_biggest_launch_week_and_fastest_fade():
    b = A.benchmarks()
    assert b.iloc[0]["game"] == "Grand Theft Auto VI"
    assert b.set_index("game")["day11_vs_peak"].idxmin() == "Grand Theft Auto VI"


def test_renamed_baldurs_gate_page_is_counted():
    # The article was renamed during launch; a single title gave a baseline of ~18 views a day.
    assert A.benchmarks().set_index("game").loc["Baldur's Gate 3", "baseline"] > 5_000


def test_network_arithmetic_matches_de_cix():
    n = A.network()
    assert n.frankfurt_downloads_per_second == pytest.approx(13.27, abs=0.01)  # DE-CIX said "about 13"
    assert n.preload_exabytes == pytest.approx(32.5e6 * 210e9 / 1e18)


# ---------------- market ----------------


def _synthetic_prices(beta=1.2, shock_day=150, shock=0.10, n=200, seed=3):
    rng = np.random.default_rng(seed)
    rm = rng.normal(0.0005, 0.012, n)
    rs = 0.0002 + beta * rm + rng.normal(0, 0.008, n)
    rs[shock_day] += shock
    idx = pd.bdate_range("2026-01-02", periods=n + 1)
    return pd.DataFrame(
        {"TTWO": 100 * np.cumprod(np.r_[1, 1 + rs]), "QQQ": 100 * np.cumprod(np.r_[1, 1 + rm])}, index=idx
    ), idx[shock_day + 1]


def test_event_study_recovers_a_planted_shock(monkeypatch):
    prices, day = _synthetic_prices()
    monkeypatch.setattr(K, "EVENTS", {"planted": (str(day.date()), [(0, 0), (1, 5)])})
    m, t, _ = K.study(prices)
    assert m.beta == pytest.approx(1.2, abs=0.15)
    row = t.set_index("window")
    assert row.loc["[+0, +0]", "car"] == pytest.approx(0.10, abs=0.02)
    assert row.loc["[+0, +0]", "significant_5pct"]
    assert not row.loc["[+1, +5]", "significant_5pct"]


def test_event_study_rejects_non_trading_day():
    r = K.returns()
    with pytest.raises(ValueError):
        K.fit(r, pd.Timestamp("2026-11-21"))  # a Saturday


def test_real_event_study_results():
    _, t, _ = K.study()
    row = t.set_index("window")
    assert row.loc["[+0, +0]", "significant_5pct"]  # results / pre-orders
    assert not row.loc["[+0, +6]", "significant_5pct"]  # launch week


# ---------------- Excel model ----------------


@pytest.mark.parametrize(("number", "name"), [(1, "low"), (2, "base"), (3, "high")])
def test_excel_formulas_match_python(tmp_path, number, name):
    formulas = pytest.importorskip("formulas")
    path = workbook.build(tmp_path / f"m{number}.xlsx", scenario=number)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        sol = formulas.ExcelModel().loads(str(path)).finish().calculate()
    val = {
        str(k).split("]")[1].replace("'", "").upper(): x.value[0][0]
        for k, x in sol.items()
        if hasattr(x, "value") and ":" not in str(k)
    }
    s = M.summary(name)
    g = M.guidance_check(s["take_two"])
    assert val["MONEY!B10"] == pytest.approx(s["take_two"])
    assert val["MONEY!B11"] == pytest.approx(0, abs=1e-6)
    assert val["MONEY!B14"] == pytest.approx(s["units_m"])
    assert val["MONEY!B17"] == pytest.approx(s["take_two_per_unit"])
    assert val["MONEY!B26"] == pytest.approx(g.coverage_low)
    assert val["MONEY!B27"] == pytest.approx(g.coverage_high)
    assert val["STREAMING!E7"] == pytest.approx(s["creators_total"])
    assert val["STREAMING!F7"] == pytest.approx(s["platforms_total"])
    assert val["STREAMING!E9"] == pytest.approx(s["top_streamer"])
    assert val["STREAMING!E11"] == pytest.approx(s["media_value"])
    assert val["SUMMARY!B5"] == pytest.approx(s["take_two"])


# ---------------- written outputs stay in sync ----------------


def test_readme_numbers_match_the_model():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    k = report.key_numbers()
    expected = [
        f"${k['take_two_base'] / 1000:.2f}bn",
        f"${k['take_two_low'] / 1000:.2f}bn to ${k['take_two_high'] / 1000:.2f}bn",
        f"{k['units_base']:.1f}m",
        f"{k['coverage_low']:.0%}-{k['coverage_high']:.0%}".replace("%-", "%-"),
        f"${k['creators_base']:.1f}m",
        f"${k['creators_low']:.1f}m to ${k['creators_high']:.1f}m",
        f"{k['cents_per_dollar']:.1f} cents",
        f"{int(k['wiki_peak']):,} views",
        f"{k['wiki_multiple']:.0f}x",
        f"{k['wiki_vs_cyberpunk']:.1f}x Cyberpunk",
        f"+{k['car_results']:.1%} beyond the market",
        f"t = {k['t_results']:.1f}",
        f"t = {k['t_launch_week']:.1f}",
        f"{k['preload_eb']:.1f} exabytes",
    ]
    missing = [e for e in expected if e not in readme]
    assert not missing, missing


def test_generated_docs_are_current():
    for name, fn in (
        ("BRIEFING.md", report.briefing),
        ("SOURCES.md", report.sources),
        ("ASSUMPTIONS.md", report.assumptions),
    ):
        assert (ROOT / "docs" / name).read_text(encoding="utf-8") == fn(), f"run `gta6-launch build` ({name})"


def test_briefing_has_no_unformatted_placeholders():
    text = report.briefing()
    assert not re.search(r"\{[a-z_]+\}", text)
    assert "nan" not in text.lower().split()

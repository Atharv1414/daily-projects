from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st
from scipy.stats import nbinom

from road_safety_scheme_evaluation.config import SCHEMES, YEAR_EFFECT, YEARS, Money, World
from road_safety_scheme_evaluation.economics import annuity, collision_value
from road_safety_scheme_evaluation.evaluate import (
    ALL,
    effect,
    estimate,
    placebo,
    site_table,
    untreated_model,
)
from road_safety_scheme_evaluation.generate import simulate
from road_safety_scheme_evaluation.model import design, fit, posterior_risk
from road_safety_scheme_evaluation.screening import compare_rankings, rank_sites
from road_safety_scheme_evaluation.severity import recording_step
from road_safety_scheme_evaluation.simulate import panel_from_truth, run, summarise


@pytest.fixture(scope="module")
def county() -> pd.DataFrame:
    return panel_from_truth(simulate(World(seed=3)))


@pytest.fixture(scope="module")
def runs() -> pd.DataFrame:
    return run(25, World(sites=1_600, treated_per_wave=45))


# ---- The model ---------------------------------------------------------------------------------


def test_the_model_recovers_what_the_county_was_built_from(county):
    model = untreated_model(county)
    found = model.coefficients()
    assert found["log major flow"] == pytest.approx(0.72, abs=0.08)
    assert found["log minor flow"] == pytest.approx(0.30, abs=0.05)
    assert found["signal junction"] == pytest.approx(0.50, abs=0.15)
    assert model.alpha == pytest.approx(0.45, abs=0.06)
    assert found["2020"] == pytest.approx(np.log(YEAR_EFFECT[2020] / YEAR_EFFECT[2016]), abs=0.12)


def test_with_one_year_the_likelihood_is_the_negative_binomial(county):
    one = county[county["year"] == 2016]
    model = fit(one)
    mu, shape = model.predict(one), 1 / model.alpha
    y = one["collisions"].to_numpy()
    textbook = nbinom.logpmf(y, shape, shape / (shape + mu)).sum()
    from scipy.special import gammaln

    assert model.log_likelihood - gammaln(y + 1).sum() == pytest.approx(textbook, rel=1e-6)


def test_the_fit_is_a_maximum(county):
    part = county[county["phase"] == "none"]
    model = fit(part)
    x, _ = design(part)
    weight = posterior_risk(
        part.groupby("site_id")["collisions"].transform("sum").to_numpy(float),
        pd.Series(model.predict(part), part.index)
        .groupby(part["site_id"])
        .transform("sum")
        .to_numpy(),
        model.alpha,
    )[0]
    score = x.T @ (part["collisions"].to_numpy() - model.predict(part) * weight)
    assert np.abs(score / len(part)).max() < 1e-3


@given(
    st.floats(0, 200), st.floats(0.01, 200), st.floats(0.01, 5)
)  # collisions, prediction, dispersion
def test_the_bayes_estimate_lies_between_the_record_and_the_model(observed, predicted, alpha):
    risk, variance = posterior_risk(np.array([observed]), np.array([predicted]), alpha)
    low, high = sorted((1.0, observed / predicted))
    assert low - 1e-9 <= risk[0] <= high + 1e-9
    assert variance[0] > 0


def test_more_years_of_record_count_for_more():
    short, _ = posterior_risk(np.array([6.0]), np.array([3.0]), 0.5)
    long, _ = posterior_risk(np.array([60.0]), np.array([30.0]), 0.5)
    assert 1 < short[0] < long[0] < 2


# ---- The three methods -------------------------------------------------------------------------


def test_an_interval_holds_its_ratio_and_narrows_with_more_collisions():
    few, many = effect(20, 25, 0.01, 5), effect(2_000, 2_500, 0.0001, 5)
    assert few.low < few.ratio < few.high
    assert many.high / many.low < few.high / few.low
    assert effect(0, 5, 0.1, 1).ratio == 0
    with pytest.raises(ValueError, match="nothing to compare"):
        effect(5, 0, 0.1, 1)


def test_an_unknown_method_is_refused(county):
    sites = site_table(county, untreated_model(county))
    with pytest.raises(ValueError, match="crystal ball"):
        estimate(sites, county, "crystal ball")


def test_only_empirical_bayes_is_right_on_average(runs):
    table = summarise(runs).set_index("method")
    assert abs(table.loc["empirical_bayes", "bias"]) < 0.02
    assert table.loc["before_after", "bias"] < -0.15
    assert table.loc["comparison", "bias"] < -0.08
    assert table.loc["empirical_bayes", "coverage"] >= 0.8
    assert table.loc["before_after", "coverage"] == 0


def test_leaving_treated_sites_out_of_the_fit_hides_part_of_the_effect(runs):
    table = summarise(runs).set_index("method")
    assert table.loc["bayes_untreated_only", "bias"] > table.loc["empirical_bayes", "bias"] + 0.01


def test_a_placebo_improves_on_paper_but_not_to_empirical_bayes(county):
    results, yearly = placebo(county, 2019, 60)
    found = results.set_index("method")
    assert found.loc["before_after", "high"] < 0.8
    assert found.loc["empirical_bayes", "low"] < 1 < found.loc["empirical_bayes", "high"]
    assert yearly.index.tolist() == list(YEARS)


def test_sites_picked_at_random_need_no_correction():
    """Without selection on the record, all that is left for the methods to disagree on is noise."""
    truth = simulate(World(seed=8, treated_per_wave=1))
    rng = np.random.default_rng(0)
    picked = rng.choice(truth.sites["site_id"], 400, replace=False)
    truth = replace(
        truth, schemes=pd.DataFrame({"site_id": picked, "scheme": "Placebo", "works_year": 2019})
    )
    panel = panel_from_truth(truth)
    sites = site_table(panel, untreated_model(panel))
    trend, bayes = (estimate(sites, panel, m).ratio for m in ("comparison", "empirical_bayes"))
    assert trend == pytest.approx(1, abs=0.1)
    assert bayes == pytest.approx(1, abs=0.1)


# ---- Severity, money and where next -------------------------------------------------------------


def test_the_recording_change_is_found_at_untreated_sites(data):
    step = recording_step(data.panel)
    assert step.low > 1
    assert step.low < 1 / (1 - 0.26) < step.high


def test_the_annuity_matches_adding_up_each_year():
    money = Money()
    by_hand = sum(1 / 1.035**year for year in range(1, 11))
    assert annuity(money) == pytest.approx(by_hand)


def test_a_collision_is_worth_the_recent_mix():
    collisions = pd.DataFrame(
        {"year": [2016, 2022, 2022], "severity": ["Fatal", "Serious", "Slight"]}
    )
    assert collision_value(collisions, Money()) == pytest.approx((275_000 + 28_000) / 2)


def test_money_follows_the_effect(analysis):
    for row in analysis.money.itertuples():
        assert row.bcr_low <= row.bcr <= row.bcr_high
        assert (row.bcr > 1) == (row.net_benefit > 0)
    table = analysis.money.pivot(index="scheme", columns="method", values="net_benefit")
    assert (table["before_after"] > table["empirical_bayes"]).all()


def test_the_bayes_ranking_forecasts_better_than_the_record(county):
    table = compare_rankings(rank_sites(county), 60).set_index("score")
    miss = (table["top_expected"] / table["top_later"] - 1).abs()
    assert miss["bayes"] < miss["recent"]
    assert table.loc["bayes", "mean_error"] < table["mean_error"].drop("bayes").min()
    assert (table["top_later"] <= table["possible"]).all()


def test_the_analysis_never_reads_the_true_effects(raw, analysis):
    (raw[0] / "truth.json").rename(raw[0] / "hidden.json")
    try:
        from road_safety_scheme_evaluation.report import analyse

        again = analyse(raw[0])
    finally:
        (raw[0] / "hidden.json").rename(raw[0] / "truth.json")
    pd.testing.assert_frame_equal(again.results, analysis.results)
    assert set(analysis.results["scheme"]) <= {ALL, *(s.name for s in SCHEMES)}

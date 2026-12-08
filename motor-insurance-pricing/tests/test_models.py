from __future__ import annotations

import numpy as np
import pytest

from motor_insurance_pricing.config import Loadings, NotFittedError, PricingError
from motor_insurance_pricing.models import (
    BookAverage,
    CurrentTariff,
    FrequencySeverityGBM,
    FrequencySeverityGLM,
    implied_pure_premium,
)
from motor_insurance_pricing.pricing import dislocation, mispricing_by_segment, technical_premium


def test_unfitted_model_refuses_to_predict(split):
    with pytest.raises(NotFittedError):
        FrequencySeverityGLM().predict_pure_premium(split.test)


def test_book_average_matches_training_totals(split, modelling):
    m = BookAverage(large_loss_loading=modelling.large_loss_loading).fit(split.train)
    expected = (m.predict_pure_premium(split.train) * split.train["exposure"]).sum()
    actual = split.train["loss_cost"].sum()
    assert expected == pytest.approx(actual, rel=1e-9)


def test_glm_balances_claim_counts_on_training_data(split):
    m = FrequencySeverityGLM().fit(split.train)
    predicted = (m.predict_frequency(split.train) * split.train["exposure"]).sum()
    assert predicted == pytest.approx(split.train["claim_count"].sum(), rel=0.01)


def test_glm_recovers_the_direction_of_known_effects(split):
    rel = FrequencySeverityGLM().fit(split.train).relativities().set_index("factor")["relativity"]
    assert rel["ncd_years"] < 1  # more no-claims years, fewer claims
    assert rel["telematics"] < 1
    assert rel["log_mileage"] > 1
    assert rel["age_band_17-20"] > rel["age_band_21-24"] > 1
    assert rel["region_London"] > rel["region_South West"]


def test_gbm_tunes_on_validation_and_is_balanced(split):
    m = FrequencySeverityGBM(tree_options=(50, 100)).fit(split.train, split.validation)
    assert set(m.tuning_) == {50, 100}
    assert m.chosen_trees_ == min(m.tuning_, key=m.tuning_.get)
    predicted = (m.predict_frequency(split.train) * split.train["exposure"]).sum()
    assert predicted == pytest.approx(split.train["claim_count"].sum(), rel=1e-6)


def test_gbm_respects_monotone_no_claims_discount(split):
    m = FrequencySeverityGBM(tree_options=(50,)).fit(split.train)
    row = split.test.iloc[[0] * 10].copy()
    row["ncd_years"] = range(10)
    freq = m.predict_frequency(row)
    assert (np.diff(freq) <= 1e-12).all()


def test_current_tariff_is_rescaled_to_training_experience(split, modelling):
    m = CurrentTariff(large_loss_loading=modelling.large_loss_loading).fit(split.train)
    expected = (m.predict_pure_premium(split.train) * split.train["exposure"]).sum()
    assert expected == pytest.approx(split.train["loss_cost"].sum(), rel=1e-9)


def test_pricing_formula_round_trips():
    loadings = Loadings()
    pure = np.array([0.0, 150.0, 900.0])
    premium = technical_premium(pure, loadings)
    assert premium[0] == pytest.approx((62 / 0.83) * 1.12)
    np.testing.assert_allclose(implied_pure_premium(premium, loadings), pure, atol=1e-9)


def test_pricing_rejects_impossible_inputs():
    with pytest.raises(PricingError):
        technical_premium(np.array([-1.0]), Loadings())
    with pytest.raises(PricingError):
        technical_premium(np.array([1.0]), Loadings(commission_rate=0.6, profit_margin=0.5))


def test_dislocation_counts_every_policy():
    current = np.array([100.0, 100, 100, 100, 100])
    proposed = np.array([70.0, 95, 100, 115, 140])
    table = dislocation(current, proposed)
    assert table["policies"].sum() == 5
    assert table.set_index("price_change").loc["within 2%", "policies"] == 1
    assert table.set_index("price_change").loc["> +25%", "policies"] == 1


def test_mispricing_by_segment_totals(split):
    pp = np.full(len(split.test), 250.0)
    table = mispricing_by_segment(split.test, pp, "region", "loss_cost")
    assert table["policies"].sum() == len(split.test)
    assert table["actual"].sum() == pytest.approx(split.test["loss_cost"].sum())

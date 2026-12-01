import numpy as np
import pytest
from sklearn.metrics import roc_auc_score

from ae_admission_mlops.evaluation import (
    capacity_metrics,
    evaluate,
    expected_calibration_error,
    paired_bootstrap_auc_difference,
    subgroup_auroc,
)


def test_ece_is_near_zero_for_calibrated_predictions():
    rng = np.random.default_rng(0)
    p = rng.random(200_000)
    y = rng.random(200_000) < p
    assert expected_calibration_error(y, p) < 0.01


def test_ece_matches_a_hand_worked_example():
    # Two bins: predictions 0.05 (observed 0.5) and 0.95 (observed 1.0).
    p = np.array([0.05, 0.05, 0.95, 0.95])
    y = np.array([0, 1, 1, 1])
    assert expected_calibration_error(y, p) == pytest.approx(0.5 * 0.45 + 0.5 * 0.05)


def test_capacity_metrics_take_the_top_share():
    p = np.array([0.9, 0.8, 0.1, 0.2, 0.3])
    y = np.array([1, 0, 1, 0, 0])
    precision, recall = capacity_metrics(y, p, share=0.4)
    assert precision == 0.5
    assert recall == 0.5


def test_evaluate_agrees_with_sklearn():
    rng = np.random.default_rng(1)
    p = rng.random(1000)
    y = (rng.random(1000) < p).astype(int)
    metrics = evaluate(y, p)
    assert metrics.auroc == pytest.approx(roc_auc_score(y, p))
    assert metrics.n == 1000
    assert metrics.as_dict()["auroc"] == round(metrics.auroc, 4)


def test_bootstrap_is_reproducible_and_centred_on_zero_for_identical_models():
    rng = np.random.default_rng(2)
    p = rng.random(800)
    y = (rng.random(800) < p).astype(int)
    first = paired_bootstrap_auc_difference(y, p, p, resamples=50, seed=3)
    second = paired_bootstrap_auc_difference(y, p, p, resamples=50, seed=3)
    assert first == second == (0.0, 0.0, 0.0)
    noisy = np.clip(p + rng.normal(0, 0.3, 800), 0, 1)
    mean, low, high = paired_bootstrap_auc_difference(y, p, noisy, resamples=100, seed=3)
    assert low > 0 and mean > 0 and high > low


def test_subgroups_cover_age_and_deprivation(month_clean):
    p = month_clean["admitted"].astype(float).to_numpy() * 0.6 + 0.2
    groups = subgroup_auroc(month_clean, p)
    assert {"age 18-64", "age 80+", "IMD quintile 1", "IMD quintile 5"} <= set(groups)
    assert all(v == 1.0 for v in groups.values())

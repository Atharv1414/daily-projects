import numpy as np
import pandas as pd
import pytest

from retention_uplift.learners import (
    ChurnRisk,
    DRLearner,
    LinearInteraction,
    RLearner,
    SLearner,
    TLearner,
    candidate_models,
    doubly_robust_scores,
)


def simple_world(n=16_000, seed=0, effect=0.3):
    """The offer works only when x0 is positive, whatever the baseline (x1) is."""
    rng = np.random.default_rng(seed)
    x = pd.DataFrame(rng.normal(size=(n, 3)), columns=["x0", "x1", "x2"])
    t = rng.integers(0, 2, n)
    without = 0.35 + 0.2 * (x["x1"] > 0).to_numpy()
    true = effect * (x["x0"] > 0).to_numpy()
    y = (rng.random(n) < without + t * true).astype(int)
    return x, t, y, true


MODELS = [LinearInteraction, SLearner, TLearner, RLearner, DRLearner]


@pytest.mark.parametrize("make", MODELS)
def test_finds_who_responds(make):
    x, t, y, true = simple_world()
    fresh, _, _, fresh_true = simple_world(4_000, seed=1)
    uplift = make().fit(x, t, y).uplift(fresh)
    helped, not_helped = uplift[fresh_true > 0].mean(), uplift[fresh_true == 0].mean()
    assert helped - not_helped > 0.15
    assert not_helped == pytest.approx(0, abs=0.08)


@pytest.mark.parametrize("make", MODELS)
def test_finds_nothing_when_there_is_nothing(make):
    x, t, y, _ = simple_world(effect=0.0)
    uplift = make().fit(x, t, y).uplift(x)
    assert abs(uplift.mean()) < 0.03
    assert uplift.std() < 0.08


def test_churn_risk_ranks_by_baseline_not_by_effect():
    x, t, y, true = simple_world()
    score = ChurnRisk().fit(x, t, y).uplift(x)
    assert abs(np.corrcoef(score, true)[0, 1]) < 0.1
    assert np.corrcoef(score, x["x1"] > 0)[0, 1] < -0.8


def test_models_accept_missing_values():
    x, t, y, _ = simple_world(4_000)
    x.loc[::7, "x2"] = np.nan
    for model in candidate_models(folds=2, seed=0):
        assert np.isfinite(model.fit(x, t, y).uplift(x)).all(), model.name


def test_fitting_is_repeatable():
    x, t, y, _ = simple_world(4_000)
    first = DRLearner(folds=2, seed=5).fit(x, t, y).uplift(x)
    np.testing.assert_array_equal(first, DRLearner(folds=2, seed=5).fit(x, t, y).uplift(x))


def test_doubly_robust_scores_survive_one_wrong_model():
    rng = np.random.default_rng(0)
    n = 400_000
    z = rng.random(n)
    propensity = 0.2 + 0.6 * z
    t = (rng.random(n) < propensity).astype(int)
    without, with_offer = 0.3 + 0.4 * z, 0.4 + 0.4 * z
    y = (rng.random(n) < np.where(t == 1, with_offer, without)).astype(float)
    nonsense = np.full(n, 0.9)
    wrong_outcomes = doubly_robust_scores(t, y, nonsense, nonsense, propensity).mean()
    wrong_propensity = doubly_robust_scores(t, y, without, with_offer, 0.5).mean()
    both_wrong = doubly_robust_scores(t, y, nonsense, nonsense, 0.5).mean()
    assert wrong_outcomes == pytest.approx(0.1, abs=0.01)
    assert wrong_propensity == pytest.approx(0.1, abs=0.01)
    assert abs(both_wrong - 0.1) > 0.03


def test_propensity_must_allow_both_choices():
    with pytest.raises(ValueError, match="propensity"):
        RLearner(propensity=1.0)

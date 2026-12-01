import numpy as np
import pytest

from ae_admission_mlops.evaluation import evaluate
from ae_admission_mlops.features import NUMERIC, matrix
from ae_admission_mlops.models import TriageBaseline, fit_model


def test_baseline_learns_rates_by_triage_and_mode(train_and_holdout):
    train, _, _ = train_and_holdout
    baseline = TriageBaseline().fit(train)
    p = baseline.predict_proba(train)
    assert p.shape == (len(train),)
    assert baseline.rates[("1", "ambulance")] > baseline.rates[("5", "walk_in")]


def test_imputation_uses_training_rows_only(train_and_holdout):
    train, _, _ = train_and_holdout
    model = fit_model("logistic", train, None, seed=0)
    imputer = (
        model.pipeline.named_steps["prep"].named_transformers_["numeric"].named_steps["impute"]
    )
    expected = matrix(train)[NUMERIC].median().to_numpy()
    np.testing.assert_allclose(imputer.statistics_, expected)


@pytest.mark.parametrize("kind", ["logistic", "gbm"])
def test_models_beat_the_triage_baseline_out_of_time(train_and_holdout, kind):
    train, calibration, holdout = train_and_holdout
    model = fit_model(kind, train, calibration, seed=0)
    y = holdout["admitted"].astype(int).to_numpy()
    learned = evaluate(y, model.predict_proba(holdout))
    rule = evaluate(y, TriageBaseline().fit(train).predict_proba(holdout))
    assert learned.auroc > rule.auroc + 0.02
    assert learned.ece < 0.05


def test_gbm_is_recalibrated_on_the_calibration_month(train_and_holdout):
    train, calibration, _ = train_and_holdout
    assert fit_model("gbm", train, calibration, seed=0).calibrator is not None
    assert fit_model("logistic", train, calibration, seed=0).calibrator is None

import numpy as np
from hypothesis import given, settings
from hypothesis import strategies as st

from ae_admission_mlops.config import DriftThresholds
from ae_admission_mlops.drift import (
    classify,
    feature_drift,
    missing_rate_jumps,
    overall_status,
    psi_categorical,
    psi_numeric,
)


def test_psi_is_zero_for_identical_data():
    values = np.random.default_rng(0).normal(size=5000)
    assert psi_numeric(values, values) == 0.0


def test_psi_flags_a_mean_shift():
    rng = np.random.default_rng(1)
    reference = rng.normal(0, 1, 5000)
    shifted = rng.normal(1.0, 1, 5000)
    assert classify(psi_numeric(reference, shifted), DriftThresholds()) == "alert"


def test_categorical_psi_handles_new_levels():
    import pandas as pd

    reference = pd.Series(["a"] * 90 + ["b"] * 10)
    current = pd.Series(["a"] * 50 + ["c"] * 50)
    assert psi_categorical(reference, current) > 0.25


@settings(max_examples=40, deadline=None)
@given(
    shift=st.floats(min_value=-3, max_value=3),
    scale=st.floats(min_value=0.2, max_value=5),
)
def test_psi_is_never_negative(shift, scale):
    rng = np.random.default_rng(7)
    reference = rng.normal(0, 1, 2000)
    current = rng.normal(shift, scale, 2000)
    assert psi_numeric(reference, current) >= 0.0


def test_feature_drift_detects_missing_news2(month_clean):
    broken = month_clean.copy()
    broken.loc[broken["arrival_mode"] == "ambulance", "news2"] = np.nan
    drifts = feature_drift(month_clean, broken, DriftThresholds())
    assert missing_rate_jumps(drifts) == ["news2"]
    assert overall_status(drifts, 0.0, DriftThresholds()) == "alert"


def test_same_month_is_stable(month_clean):
    drifts = feature_drift(month_clean, month_clean, DriftThresholds())
    assert overall_status(drifts, 0.0, DriftThresholds()) == "stable"

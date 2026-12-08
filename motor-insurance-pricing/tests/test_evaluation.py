from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.extra.numpy import arrays

from motor_insurance_pricing.evaluation import (
    actual_to_expected,
    calibration_table,
    cluster_bootstrap,
    double_lift,
    gini,
    lorenz_curve,
    poisson_deviance,
)

positive = arrays(np.float64, st.integers(5, 60), elements=st.floats(0.01, 1000))


def test_gini_of_perfect_ranking_beats_random_and_reverse():
    rng = np.random.default_rng(0)
    losses = rng.gamma(0.5, 400, 2000)
    exposure = np.ones_like(losses)
    perfect = gini(losses, losses, exposure)
    noise = gini(losses, rng.random(2000), exposure)
    reverse = gini(losses, -losses, exposure)
    assert perfect > 0.4
    assert abs(noise) < 0.05
    assert reverse == pytest.approx(-perfect, abs=1e-9)


@settings(max_examples=60, deadline=None)
@given(positive, st.integers(0, 10_000))
def test_gini_is_invariant_to_monotone_rescaling(losses, seed):
    rng = np.random.default_rng(seed)
    pred = rng.random(len(losses)) + 0.1
    exposure = rng.random(len(losses)) + 0.1
    a = gini(losses, pred, exposure)
    b = gini(losses, np.log(pred) * 3 + 7, exposure)
    assert a == pytest.approx(b, abs=1e-12)
    assert -1.0 <= a <= 1.0


@settings(max_examples=60, deadline=None)
@given(positive)
def test_lorenz_curve_runs_from_origin_to_one_and_never_decreases(losses):
    pred = np.arange(len(losses), dtype=float)
    x, y = lorenz_curve(losses, pred, np.ones_like(losses))
    assert x[0] == 0 and y[0] == 0
    assert x[-1] == pytest.approx(1) and y[-1] == pytest.approx(1)
    assert (np.diff(x) >= 0).all() and (np.diff(y) >= -1e-12).all()


def test_poisson_deviance_is_lowest_at_the_true_rate():
    rng = np.random.default_rng(3)
    df = pd.DataFrame({"exposure": np.ones(20_000)})
    df["claim_count"] = rng.poisson(0.1, len(df))
    truth = poisson_deviance(df, np.full(len(df), 0.1))
    assert truth < poisson_deviance(df, np.full(len(df), 0.05))
    assert truth < poisson_deviance(df, np.full(len(df), 0.2))


def test_actual_to_expected_and_calibration_agree():
    df = pd.DataFrame({"exposure": [1.0, 0.5, 1.0, 1.0], "loss": [100.0, 0.0, 300.0, 0.0]})
    pp = np.array([100.0, 100.0, 100.0, 100.0])
    assert actual_to_expected(df, pp, "loss") == pytest.approx(400 / 350)
    table = calibration_table(df, pp, "loss", bins=2)
    total_actual = (table["actual_cost"] * table["exposure"]).sum()
    assert total_actual == pytest.approx(400)


def test_double_lift_bands_are_normalised():
    rng = np.random.default_rng(5)
    n = 5000
    df = pd.DataFrame({"exposure": np.ones(n), "loss": rng.gamma(1.0, 100, n)})
    a, b = rng.random(n) + 0.5, rng.random(n) + 0.5
    table = double_lift(df, a, b, "loss", bins=5)
    assert len(table) == 5
    # bands hold (almost exactly) equal exposure, so each normalised column averages ~1
    for col in ("model_a", "model_b", "actual"):
        assert table[col].mean() == pytest.approx(1.0, rel=1e-3)
    assert table["model_a"].iloc[0] < table["model_a"].iloc[-1]


def test_cluster_bootstrap_resamples_whole_policyholders():
    df = pd.DataFrame({"policyholder_id": [1, 1, 2, 2, 3], "value": [1.0, 1.0, 5.0, 5.0, 9.0]})
    counts: list[pd.Series] = []

    def stat(frame, rows):
        part = frame.iloc[rows]
        counts.append(part["policyholder_id"].value_counts())
        return part["value"].mean()

    interval = cluster_bootstrap(df, stat, samples=50, seed=1)
    assert interval.low <= interval.estimate <= interval.high
    # policyholders 1 and 2 own two rows each, so they always arrive as pairs
    for c in counts:
        assert c.get(1, 0) % 2 == 0 and c.get(2, 0) % 2 == 0
    assert len(counts) == 51

import numpy as np
import pandas as pd
import pytest

from saas_retention.survival import kaplan_meier, logrank_test, median_survival, survival_at, tenure_table


def test_kaplan_meier_matches_hand_calculation():
    # durations with censoring: events at 2, 3, 3; censored at 2 and 5
    km = kaplan_meier(np.array([2, 2, 3, 3, 5]), np.array([1, 0, 1, 1, 0]))
    assert km.loc[2, "survival"] == pytest.approx(4 / 5)
    assert km.loc[3, "survival"] == pytest.approx(4 / 5 * (1 - 2 / 3))
    assert survival_at(km, 1) == 1.0 and survival_at(km, 4) == pytest.approx(4 / 15)
    assert median_survival(km) == 3


def test_confidence_band_contains_estimate():
    rng = np.random.default_rng(0)
    km = kaplan_meier(rng.integers(1, 24, 300), rng.integers(0, 2, 300))
    assert (km["ci_low"] <= km["survival"] + 1e-12).all() and (km["survival"] <= km["ci_high"] + 1e-12).all()


def test_logrank_detects_difference_and_not_noise():
    rng = np.random.default_rng(1)
    fast, slow = rng.geometric(0.15, 400), rng.geometric(0.05, 400)
    d = np.r_[fast, slow]
    assert logrank_test(d, np.ones_like(d), np.r_[["a"] * 400, ["b"] * 400]).p_value < 1e-6
    same = rng.geometric(0.1, 800)
    assert logrank_test(same, np.ones_like(same), np.r_[["a"] * 400, ["b"] * 400]).p_value > 0.01


def test_logrank_requires_two_groups():
    with pytest.raises(ValueError):
        logrank_test(np.array([1, 2]), np.array([1, 1]), np.array(["a", "a"]))


def test_tenure_table_censors_active_accounts():
    a = pd.DataFrame(
        {
            "signup_month": pd.to_datetime(["2025-01-01", "2025-06-01"]),
            "churn_month": pd.to_datetime(["2025-04-01", None]),
        }
    )
    t = tenure_table(a, pd.Timestamp("2025-12-01"))
    assert t["duration"].tolist() == [3, 7]
    assert t["event"].tolist() == [1, 0]

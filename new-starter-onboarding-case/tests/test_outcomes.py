import numpy as np
import pandas as pd
import pytest

from new_starter_onboarding_case import outcomes


def test_person_weeks_builds_the_risk_set():
    cases = pd.DataFrame(
        {
            "status": ["started", "withdrew"],
            "days_to_start": [15.0, np.nan],
            "Candidate withdrew": [np.nan, 9.0],
            "role": ["Security officer", "Security officer"],
        },
        index=["A", "B"],
    )
    pw = outcomes.person_weeks(cases)
    assert pw[pw["case_id"] == "A"]["week"].tolist() == [1, 2, 3]
    assert pw[pw["case_id"] == "A"]["withdrew"].sum() == 0
    assert pw[pw["case_id"] == "B"]["withdrew"].tolist() == [0, 1]


def test_withdrawal_hazard_rises_with_waiting(results):
    o = results.outcomes
    assert o["withdraw_per_week"].odds_ratio > 1.2
    assert o["withdraw_per_week"].low > 1


def test_withdrawal_probability_grows_with_the_wait(results):
    model = results.outcomes["withdrawal_model"]
    p = outcomes.withdrawal_probability(model, np.array([7, 14, 28, 42]), "Cleaning operative")
    assert np.all(np.diff(p) > 0)
    assert 0 < p[0] < p[-1] < 1


def test_not_being_ready_raises_early_attrition(results):
    o = results.outcomes
    c = o["comparison"]
    assert c.not_ready_rate > c.ready_rate
    assert c.low > 0
    assert o["not_ready_or"].low > 1
    assert o["not_ready_or"].odds_ratio == pytest.approx(np.exp(0.62), rel=0.35)  # planted


def test_headline_rates_are_plausible(results):
    o = results.outcomes
    assert 18 <= o["median_days_to_start"] <= 26
    assert 0.05 < o["withdrawal_rate"] < 0.2
    assert 0.3 < o["day_one_ready"] < 0.7

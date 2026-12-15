import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from retention_uplift.config import Economics, Settings
from retention_uplift.evaluation import (
    bootstrap_qini,
    calibration_slope,
    mean_interval,
    qini_curve,
    uplift_by_band,
)
from retention_uplift.policy import (
    customer_value,
    expected_gain,
    policy_profit_terms,
    realised_profit,
)

ECONOMICS = Economics()  # GBP 3 x 12 months, GBP 2.50 a call, GBP 17 network cost, 24 months


def test_profit_worked_by_hand():
    price = np.full(4, 37.0)  # worth (37 - 17) x 24 = 480 if they stay
    stayed, offered = np.array([1, 1, 0, 0]), np.array([0, 1, 0, 1])
    profit = realised_profit(stayed, offered, price, ECONOMICS)
    np.testing.assert_allclose(profit, [480, 480 - 36 - 2.5, 0, -2.5])


def test_discounting_someone_who_would_stay_anyway_costs_money():
    gain = expected_gain(np.array([1.0]), np.array([0.0]), np.array([37.0]), ECONOMICS)
    assert gain[0] == pytest.approx(-38.5)


def test_break_even_uplift():
    # 480(s + u) - 36(s + u) - 2.5 - 480s = 0 with s = 0.8 gives u = 31.3 / 444.
    gain = expected_gain(np.array([0.8]), np.array([31.3 / 444]), np.array([37.0]), ECONOMICS)
    assert gain[0] == pytest.approx(0, abs=1e-9)


@settings(deadline=None)
@given(
    stay=st.floats(0, 1),
    low=st.floats(-1, 1),
    extra=st.floats(0, 1),
    price=st.floats(20, 80),
)
def test_more_uplift_is_never_worth_less(stay, low, extra, price):
    args = (np.array([price]), ECONOMICS)
    if customer_value(*args)[0] < ECONOMICS.discount_total:
        return
    worse = expected_gain(np.array([stay]), np.array([low]), *args)[0]
    better = expected_gain(np.array([stay]), np.array([low + extra]), *args)[0]
    assert better >= worse - 1e-9


def fake_pilot(n=200_000, seed=0):
    rng = np.random.default_rng(seed)
    responsive = rng.random(n) < 0.2
    t = rng.integers(0, 2, n)
    y = (rng.random(n) < 0.8 + 0.15 * responsive * t).astype(int)
    return responsive.astype(float), t, y


def test_policy_estimate_is_right_and_predictions_only_narrow_it():
    responsive, t, y = fake_pilot()
    price = np.full(len(t), 37.0)
    profit = realised_profit(y, t, price, ECONOMICS)
    offer = responsive > 0
    truth = 0.2 * (0.95 * 444 - 2.5 - 0.8 * 480)
    plain = mean_interval(policy_profit_terms(offer, t, profit))
    helped = mean_interval(policy_profit_terms(offer, t, profit, 0.8 * 480, 0.95 * 444 - 2.5))
    misled = mean_interval(policy_profit_terms(offer, t, profit, 999.0, -50.0))
    for interval in (plain, helped, misled):
        assert interval.low - 0.5 < truth < interval.high + 0.5
    assert helped.high - helped.low < (plain.high - plain.low) / 2


def test_offering_to_nobody_gains_nothing():
    _, t, y = fake_pilot(1_000)
    terms = policy_profit_terms(np.zeros(1_000, dtype=bool), t, y * 100.0)
    assert (terms == 0).all()


def test_qini_prefers_the_right_order_to_random_to_reversed():
    responsive, t, y = fake_pilot()
    noise = np.random.default_rng(1).random(len(t))
    good, random, bad = (
        qini_curve(s, t, y).coefficient for s in (responsive, noise, 1 - responsive)
    )
    assert good > 5
    assert abs(random) < 1.5
    assert bad < -5


def test_qini_curve_starts_at_zero_and_ends_at_the_average_effect():
    responsive, t, y = fake_pilot()
    curve = qini_curve(responsive, t, y)
    assert curve.kept[0] == 0
    assert curve.kept[-1] == pytest.approx((y[t == 1].mean() - y[t == 0].mean()) * 1000)


def test_tied_scores_do_not_leak_the_order_of_the_file():
    responsive, t, y = fake_pilot()
    order = np.argsort(-responsive, kind="stable")  # best customers first in the file
    constant = np.zeros(len(t))
    assert abs(qini_curve(constant, t[order], y[order]).coefficient) < 1.5


def test_bootstrap_compares_models_on_the_same_customers():
    responsive, t, y = fake_pilot(20_000)
    scores = {"base": responsive, "same": responsive * 2, "worse": 1 - responsive}
    frame = bootstrap_qini(scores, t, y, rounds=30, seed=0, against="base").set_index("model")
    assert frame.loc["same", "gain_low"] == frame.loc["same", "gain_high"] == 0
    assert frame.loc["worse", "gain_high"] < 0


def test_bands_cover_everyone_and_measure_the_right_effect():
    responsive, t, y = fake_pilot()
    bands = uplift_by_band(responsive, t, y, bands=5)
    assert bands["customers"].sum() == len(t)
    assert bands.loc[0, "measured"] == pytest.approx(0.15, abs=0.015)
    assert bands.loc[1:, "measured"].abs().max() < 0.015


@pytest.mark.parametrize(("stretch", "expected"), [(1.0, 1.0), (2.0, 0.5)])
def test_calibration_slope_shows_exaggeration(stretch, expected):
    responsive, t, y = fake_pilot(400_000)
    assert calibration_slope(0.15 * stretch * responsive, t, y) == pytest.approx(expected, abs=0.15)


def test_settings_come_from_the_environment_and_are_checked(monkeypatch):
    monkeypatch.setenv("UPLIFT_CUSTOMERS", "5000")
    assert Settings.from_env().customers == 5_000
    assert Settings.from_env(customers=9_000).customers == 9_000
    monkeypatch.setenv("UPLIFT_CUSTOMERS", "lots")
    with pytest.raises(ValueError, match="UPLIFT_CUSTOMERS"):
        Settings.from_env()
    with pytest.raises(ValueError, match="1,000"):
        Settings(customers=10)
    with pytest.raises(ValueError, match="contact_cost"):
        Economics(contact_cost=-1)

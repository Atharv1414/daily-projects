from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.optimize import brentq
from scipy.stats import norm

from federated_readmission.privacy import ORDERS, epsilon_spent, noise_for, renyi_step


def exact_gaussian_epsilon(sigma: float, steps: int, delta: float) -> float:
    """The true epsilon without subsampling (Balle and Wang, 2018). Steps combine exactly."""
    mu = np.sqrt(steps) / sigma

    def gap(epsilon: float) -> float:
        first = norm.cdf(mu / 2 - epsilon / mu)
        return first - np.exp(epsilon) * norm.cdf(-mu / 2 - epsilon / mu) - delta

    return brentq(gap, 0, 200)


@pytest.mark.parametrize("sigma, steps", [(5, 1), (5, 10), (20, 100), (2, 1)])
def test_never_claims_more_privacy_than_there_is(sigma, steps):
    truth = exact_gaussian_epsilon(sigma, steps, 1e-6)
    claimed = epsilon_spent(1.0, sigma, steps, 1e-6)
    assert truth <= claimed <= 1.15 * truth


def test_full_sampling_has_the_textbook_formula():
    np.testing.assert_allclose(renyi_step(1.0, 3.0), ORDERS / 18)


def test_order_two_matches_direct_integration():
    q, sigma = 0.1, 1.5
    z = np.linspace(-30, 30, 200_001)
    base = norm.pdf(z, 0, sigma)
    mixed = (1 - q) * base + q * norm.pdf(z, 1, sigma)
    direct = np.log(np.sum(mixed**2 / np.maximum(base, 1e-300)) * (z[1] - z[0]))
    assert renyi_step(q, sigma)[0] == pytest.approx(direct, rel=1e-6)


@settings(max_examples=30, deadline=None)
@given(q=st.floats(0.005, 0.5), sigma=st.floats(0.8, 20), steps=st.integers(1, 500))
def test_more_noise_fewer_steps_and_smaller_samples_all_help(q, sigma, steps):
    base = epsilon_spent(q, sigma, steps, 1e-6)
    assert epsilon_spent(q, sigma * 1.5, steps, 1e-6) <= base
    assert epsilon_spent(q, sigma, steps + 50, 1e-6) >= base
    assert epsilon_spent(q / 2, sigma, steps, 1e-6) <= base


@pytest.mark.parametrize("target", [0.1, 1.0, 8.0])
def test_noise_search_meets_the_target_without_waste(target):
    sigma = noise_for(target, 1e-6, 0.05, 300)
    assert epsilon_spent(0.05, sigma, 300, 1e-6) <= target
    assert epsilon_spent(0.05, sigma * 0.99, 300, 1e-6) > target


def test_edges():
    assert epsilon_spent(0.0, 1.0, 100, 1e-6) == 0
    assert epsilon_spent(0.1, 1.0, 0, 1e-6) == 0
    for bad in (lambda: renyi_step(1.5, 1), lambda: renyi_step(0.5, 0)):
        with pytest.raises(ValueError):
            bad()
    with pytest.raises(ValueError):
        epsilon_spent(0.1, 1, 1, 0)
    with pytest.raises(ValueError):
        noise_for(-1, 1e-6, 0.1, 10)

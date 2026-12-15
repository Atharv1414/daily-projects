"""Turning predictions into a decision, in pounds."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from retention_uplift.config import Economics


def customer_value(monthly_price: np.ndarray, economics: Economics) -> np.ndarray:
    """What a customer who stays is worth, before any discount."""
    return (monthly_price - economics.network_cost_per_month) * economics.value_months


def realised_profit(
    stayed: np.ndarray, offered: np.ndarray, monthly_price: np.ndarray, economics: Economics
) -> np.ndarray:
    """Profit actually made. The discount is paid to everyone who accepts and stays, including
    those who would have stayed anyway. That hidden cost is what decides this problem."""
    value = customer_value(monthly_price, economics)
    return stayed * (value - offered * economics.discount_total) - offered * economics.contact_cost


def expected_gain(
    stay_without: np.ndarray,
    uplift: np.ndarray,
    monthly_price: np.ndarray,
    economics: Economics,
) -> np.ndarray:
    """Expected extra profit from making the offer to each customer."""
    stay_with = np.clip(stay_without + uplift, 0.0, 1.0)
    value = customer_value(monthly_price, economics)
    return (
        stay_with * (value - economics.discount_total)
        - stay_without * value
        - economics.contact_cost
    )


@dataclass(frozen=True)
class Policy:
    """Offer the discount where `score` is above `threshold`."""

    name: str
    score: np.ndarray
    threshold: float = 0.0

    @property
    def offer(self) -> np.ndarray:
        return self.score > self.threshold

    @property
    def share(self) -> float:
        return float(self.offer.mean())


def policy_profit_terms(
    offer: np.ndarray,
    offered: np.ndarray,
    profit: np.ndarray,
    expected_without: np.ndarray | float = 0.0,
    expected_with: np.ndarray | float = 0.0,
    propensity: float = 0.5,
) -> np.ndarray:
    """Per-customer terms whose mean estimates the gain of a policy over offering nobody.

    Among customers the policy would offer to, this compares those the pilot happened to offer
    with those it did not. `expected_*` are predictions of profit from a model that has not seen
    these customers. They only remove noise: because the pilot was randomised, the estimate is
    right on average even if the predictions are nonsense. Leaving them at zero gives the plain
    estimate, whose interval is several times wider.
    """
    effect = (
        expected_with
        - expected_without
        + offered * (profit - expected_with) / propensity
        - (1 - offered) * (profit - expected_without) / (1 - propensity)
    )
    return np.where(offer, effect, 0.0)

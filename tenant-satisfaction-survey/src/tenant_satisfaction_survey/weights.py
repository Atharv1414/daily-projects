"""Raking: weights that make the people who answered look like all the tenants."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .planning import Z95

MARGINS = ("age_band", "tenure", "home_type", "neighbourhood", "has_email", "repair_state")


@dataclass(frozen=True)
class Estimate:
    value: float
    low: float
    high: float
    responses: int

    @property
    def standard_error(self) -> float:
        return (self.high - self.low) / (2 * Z95)


def rake(
    sample: pd.DataFrame,
    population: pd.DataFrame,
    margins: tuple[str, ...] = MARGINS,
    cap: float = 5.0,
    rounds: int = 200,
    tolerance: float = 1e-6,
) -> np.ndarray:
    """Adjusts each margin in turn until all of them match. Weights average 1.

    No weight may pass `cap`, because one rare person should not speak for a street.
    A group nobody answered from cannot be weighted up, so that is an error and not a silent gap.
    """
    weights = np.ones(len(sample))
    targets, codes = [], []
    for margin in margins:
        share = population[margin].value_counts(normalize=True)
        code = pd.Categorical(sample[margin], share.index).codes
        if (code < 0).any() or len(np.unique(code)) < len(share):
            raise ValueError(
                f"'{margin}' has a group with no responses, or one not in the register"
            )
        targets.append(share.to_numpy())
        codes.append(code)
    for _ in range(rounds):
        before = weights.copy()
        for target, code in zip(targets, codes, strict=True):
            now = np.bincount(code, weights, len(target)) / weights.sum()
            weights = weights * (target / now)[code]
        weights = _capped(weights, cap)
        if np.abs(weights - before).max() < tolerance:
            break
    return weights


def _capped(weights: np.ndarray, cap: float) -> np.ndarray:
    """Average 1 and never above the cap. Rescaling after a cut can push over again, so repeat."""
    weights = weights / weights.mean()
    while weights.max() > cap * (1 + 1e-9):
        weights = np.minimum(weights, cap)
        weights = weights / weights.mean()
    return weights


def design_effect(weights: np.ndarray) -> float:
    """Kish: how many times more responses are needed because they do not count equally."""
    return float(len(weights) * (weights**2).sum() / weights.sum() ** 2)


def proportion(answers: np.ndarray, weights: np.ndarray | None = None) -> Estimate:
    """A weighted share with a 95% interval that allows for the weights (linearisation)."""
    y = np.asarray(answers, float)
    w = np.ones(len(y)) if weights is None else np.asarray(weights, float)
    value = float((w * y).sum() / w.sum())
    n = len(y)
    variance = n / (n - 1) * ((w * (y - value)) ** 2).sum() / w.sum() ** 2
    half = Z95 * float(np.sqrt(variance))
    return Estimate(value, value - half, value + half, n)


def difference(after: Estimate, before: Estimate) -> Estimate:
    value = after.value - before.value
    half = Z95 * float(np.hypot(after.standard_error, before.standard_error))
    return Estimate(value, value - half, value + half, after.responses + before.responses)

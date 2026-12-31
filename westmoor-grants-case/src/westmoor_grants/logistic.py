"""Logistic regression by iteratively reweighted least squares.

Written out rather than imported because the business case has to defend the
numbers: the standard errors, the confidence intervals on the odds ratios and the
separation guard are all things a trustee can be walked through. It is the textbook
Newton-Raphson update with a small ridge term for stability.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class FitResult:
    names: tuple[str, ...]
    coefficients: np.ndarray
    standard_errors: np.ndarray
    iterations: int
    converged: bool
    log_likelihood: float
    null_log_likelihood: float
    observations: int

    @property
    def odds_ratios(self) -> np.ndarray:
        return np.exp(self.coefficients)

    def odds_ratio_interval(self, level: float = 0.95) -> np.ndarray:
        z = 1.959963984540054 if abs(level - 0.95) < 1e-9 else _z_for(level)
        low = np.exp(self.coefficients - z * self.standard_errors)
        high = np.exp(self.coefficients + z * self.standard_errors)
        return np.column_stack([low, high])

    def z_values(self) -> np.ndarray:
        with np.errstate(divide="ignore", invalid="ignore"):
            return np.where(self.standard_errors > 0, self.coefficients / self.standard_errors, 0.0)

    def p_values(self) -> np.ndarray:
        return np.array([2 * (1 - _normal_cdf(abs(z))) for z in self.z_values()])

    @property
    def mcfadden_r2(self) -> float:
        if self.null_log_likelihood == 0:
            return 0.0
        return round(1 - self.log_likelihood / self.null_log_likelihood, 4)

    def predict(self, design: np.ndarray) -> np.ndarray:
        return _sigmoid(design @ self.coefficients)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return np.where(x >= 0, 1 / (1 + np.exp(-x)), np.exp(x) / (1 + np.exp(x)))


def _normal_cdf(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _z_for(level: float) -> float:
    """Inverse normal by bisection: one fewer dependency, accurate enough for a CI."""
    target = 1 - (1 - level) / 2
    low, high = 0.0, 10.0
    for _ in range(100):
        mid = (low + high) / 2
        if _normal_cdf(mid) < target:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def fit(
    design: np.ndarray,
    outcome: np.ndarray,
    names: tuple[str, ...],
    *,
    ridge: float = 1e-6,
    max_iterations: int = 60,
    tolerance: float = 1e-9,
) -> FitResult:
    """Fits the model. The ridge term is tiny: it stops a perfectly separating
    column from sending a coefficient to infinity without meaningfully biasing
    anything else."""
    if design.ndim != 2:
        raise ValueError("the design matrix must be two-dimensional")
    if design.shape[0] != outcome.shape[0]:
        raise ValueError("design and outcome must have the same number of rows")
    if design.shape[1] != len(names):
        raise ValueError("there must be one name per column")
    if not np.all(np.isin(outcome, (0, 1))):
        raise ValueError("the outcome must be zero or one")

    beta = np.zeros(design.shape[1])
    converged = False
    iterations = 0
    for step_number in range(1, max_iterations + 1):
        iterations = step_number
        probability = _sigmoid(design @ beta)
        weights = np.clip(probability * (1 - probability), 1e-10, None)
        gradient = design.T @ (outcome - probability) - ridge * beta
        hessian = (design.T * weights) @ design + ridge * np.eye(design.shape[1])
        step = np.linalg.solve(hessian, gradient)
        beta = beta + step
        if np.max(np.abs(step)) < tolerance:
            converged = True
            break

    probability = _sigmoid(design @ beta)
    weights = np.clip(probability * (1 - probability), 1e-10, None)
    covariance = np.linalg.inv((design.T * weights) @ design + ridge * np.eye(design.shape[1]))
    standard_errors = np.sqrt(np.diag(covariance))

    base = float(np.mean(outcome))
    return FitResult(
        names=names,
        coefficients=beta,
        standard_errors=standard_errors,
        iterations=iterations,
        converged=converged,
        log_likelihood=_log_likelihood(probability, outcome),
        null_log_likelihood=_log_likelihood(np.full_like(outcome, base, dtype=float), outcome),
        observations=int(design.shape[0]),
    )


def _log_likelihood(probability: np.ndarray, outcome: np.ndarray) -> float:
    safe = np.clip(probability, 1e-12, 1 - 1e-12)
    return float(np.sum(outcome * np.log(safe) + (1 - outcome) * np.log(1 - safe)))


def auc(scores: np.ndarray, outcome: np.ndarray) -> float:
    """Area under the ROC curve, by the rank identity, ties handled properly."""
    positives = scores[outcome == 1]
    negatives = scores[outcome == 0]
    if positives.size == 0 or negatives.size == 0:
        return float("nan")
    order = np.argsort(np.concatenate([positives, negatives]), kind="mergesort")
    ranks = np.empty(order.size, dtype=float)
    ranks[order] = np.arange(1, order.size + 1)
    values = np.concatenate([positives, negatives])
    # average ranks within ties
    for value in np.unique(values):
        mask = values == value
        if mask.sum() > 1:
            ranks[mask] = ranks[mask].mean()
    rank_sum = ranks[: positives.size].sum()
    return float(
        (rank_sum - positives.size * (positives.size + 1) / 2) / (positives.size * negatives.size)
    )


def calibration_table(scores: np.ndarray, outcome: np.ndarray, bins: int = 5) -> list[dict]:
    """Predicted against observed, in equal-count bins: the check that matters when a
    model is used to decide where to spend officer time."""
    order = np.argsort(scores)
    chunks = np.array_split(order, bins)
    rows = []
    for index, chunk in enumerate(chunks, start=1):
        if chunk.size == 0:
            continue
        rows.append(
            {
                "bin": index,
                "bids": int(chunk.size),
                "predicted": round(float(np.mean(scores[chunk])), 4),
                "observed": round(float(np.mean(outcome[chunk])), 4),
            }
        )
    return rows

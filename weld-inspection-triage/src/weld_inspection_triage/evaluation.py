"""Scores, intervals and calibration — the parts that decide whether a result is believable."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score


def score_pair(labels: np.ndarray, scores: np.ndarray) -> tuple[float, float]:
    """Average precision and ROC AUC.

    Average precision leads because at a 4% defect rate it is the one that moves: ROC AUC is
    dominated by the ninety-six per cent of welds that are sound and looks respectable for a model
    that finds nothing.
    """
    if len(np.unique(labels)) < 2:
        return float("nan"), float("nan")
    return (
        float(average_precision_score(labels, scores)),
        float(roc_auc_score(labels, scores)),
    )


def bootstrap_interval(
    labels: np.ndarray,
    scores: np.ndarray,
    *,
    metric: str = "average_precision",
    draws: int = 400,
    seed: int = 0,
    level: float = 0.95,
) -> tuple[float, float, float]:
    """Point estimate and a percentile interval, resampling welds with replacement."""
    rng = np.random.default_rng(seed)
    point = score_pair(labels, scores)[0 if metric == "average_precision" else 1]
    values: list[float] = []
    for _ in range(draws):
        rows = rng.integers(0, labels.size, size=labels.size)
        if len(np.unique(labels[rows])) < 2:
            continue
        pair = score_pair(labels[rows], scores[rows])
        values.append(pair[0 if metric == "average_precision" else 1])
    if not values:
        return point, float("nan"), float("nan")
    low = float(np.quantile(values, (1 - level) / 2))
    high = float(np.quantile(values, 1 - (1 - level) / 2))
    return point, low, high


def paired_bootstrap_difference(
    labels: np.ndarray,
    scores_a: np.ndarray,
    scores_b: np.ndarray,
    *,
    draws: int = 400,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Difference in average precision between two models, on the same resampled welds.

    Paired, because the two models are scored on identical welds: comparing two independent
    intervals throws away that pairing and makes a real difference look like noise.
    """
    rng = np.random.default_rng(seed)
    point = score_pair(labels, scores_a)[0] - score_pair(labels, scores_b)[0]
    differences: list[float] = []
    for _ in range(draws):
        rows = rng.integers(0, labels.size, size=labels.size)
        if len(np.unique(labels[rows])) < 2:
            continue
        first = score_pair(labels[rows], scores_a[rows])[0]
        second = score_pair(labels[rows], scores_b[rows])[0]
        differences.append(first - second)
    if not differences:
        return point, float("nan"), float("nan")
    return point, float(np.quantile(differences, 0.025)), float(np.quantile(differences, 0.975))


@dataclass(frozen=True)
class CalibrationReport:
    """How close the model's probabilities are to the truth they claim."""

    brier: float
    expected_calibration_error: float
    bins: list[dict[str, float]]


def calibration_report(labels: np.ndarray, scores: np.ndarray, bins: int = 10) -> CalibrationReport:
    """Reliability by equal-count bins: equal width leaves the top bins almost empty here."""
    order = np.argsort(scores)
    labels = labels[order].astype(float)
    scores = scores[order]
    chunks = np.array_split(np.arange(labels.size), bins)

    rows: list[dict[str, float]] = []
    error = 0.0
    for chunk in chunks:
        if chunk.size == 0:
            continue
        predicted = float(scores[chunk].mean())
        observed = float(labels[chunk].mean())
        rows.append(
            {
                "welds": float(chunk.size),
                "mean_predicted": predicted,
                "observed_rate": observed,
            }
        )
        error += chunk.size / labels.size * abs(predicted - observed)
    brier = float(np.mean((scores - labels) ** 2))
    return CalibrationReport(brier=brier, expected_calibration_error=error, bins=rows)


def lift_at_budget(labels: np.ndarray, scores: np.ndarray, share: float) -> float:
    """Share of all defects caught by inspecting the top `share` of welds by score."""
    count = max(1, int(round(share * labels.size)))
    order = np.argsort(-scores)[:count]
    total = labels.sum()
    if total == 0:
        return float("nan")
    return float(labels[order].sum() / total)

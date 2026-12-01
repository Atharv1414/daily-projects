"""Metrics that matter for a bed-management early warning: discrimination, calibration, and
how good the top of the list is when only a fixed share of patients can be flagged."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

AGE_BANDS = [(0, 17, "0-17"), (18, 64, "18-64"), (65, 79, "65-79"), (80, 200, "80+")]


@dataclass(frozen=True)
class Metrics:
    n: int
    prevalence: float
    auroc: float
    average_precision: float
    brier: float
    ece: float
    calibration_in_the_large: float
    precision_at_capacity: float
    recall_at_capacity: float

    def as_dict(self) -> dict[str, float]:
        return {k: round(v, 4) if isinstance(v, float) else v for k, v in asdict(self).items()}


def expected_calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Weighted mean |observed rate - mean prediction| over equal-width probability bins."""
    y = np.asarray(y, dtype=float)
    p = np.asarray(p, dtype=float)
    edges = np.linspace(0.0, 1.0, bins + 1)
    index = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for b in range(bins):
        mask = index == b
        if mask.any():
            total += mask.mean() * abs(y[mask].mean() - p[mask].mean())
    return float(total)


def capacity_metrics(y: np.ndarray, p: np.ndarray, share: float) -> tuple[float, float]:
    """Precision and recall when the top `share` of patients by risk are flagged."""
    k = max(1, int(round(len(p) * share)))
    top = np.argsort(-p, kind="stable")[:k]
    hits = float(np.asarray(y)[top].sum())
    positives = float(np.sum(y))
    return hits / k, (hits / positives if positives else 0.0)


def evaluate(y: np.ndarray, p: np.ndarray, capacity_share: float = 0.2) -> Metrics:
    y = np.asarray(y).astype(int)
    p = np.asarray(p, dtype=float)
    precision, recall = capacity_metrics(y, p, capacity_share)
    return Metrics(
        n=len(y),
        prevalence=float(y.mean()),
        auroc=float(roc_auc_score(y, p)),
        average_precision=float(average_precision_score(y, p)),
        brier=float(brier_score_loss(y, p)),
        ece=expected_calibration_error(y, p),
        calibration_in_the_large=float(p.mean() - y.mean()),
        precision_at_capacity=precision,
        recall_at_capacity=recall,
    )


def age_band(age: pd.Series) -> pd.Series:
    labels = pd.Series("unknown", index=age.index)
    for low, high, label in AGE_BANDS:
        labels[(age >= low) & (age <= high)] = label
    return labels


def subgroup_auroc(frame: pd.DataFrame, p: np.ndarray) -> dict[str, float]:
    """AUROC within age bands and deprivation quintiles (IMD deciles 1-2 = most deprived)."""
    y = frame["admitted"].astype(int).to_numpy()
    groups: dict[str, np.ndarray] = {}
    bands = age_band(frame["age"]).to_numpy()
    for _, _, label in AGE_BANDS:
        groups[f"age {label}"] = bands == label
    quintile = np.ceil(frame["imd_decile"].to_numpy() / 2)
    for q in range(1, 6):
        groups[f"IMD quintile {q}"] = quintile == q
    result: dict[str, float] = {}
    for name, mask in groups.items():
        if mask.sum() >= 50 and 0 < y[mask].mean() < 1:
            result[name] = round(float(roc_auc_score(y[mask], p[mask])), 4)
    return result


def paired_bootstrap_auc_difference(
    y: np.ndarray, p_new: np.ndarray, p_old: np.ndarray, resamples: int = 300, seed: int = 0
) -> tuple[float, float, float]:
    """Mean and 95% percentile interval of AUROC(new) - AUROC(old), resampling patients."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y).astype(int)
    n = len(y)
    diffs = np.empty(resamples)
    for i in range(resamples):
        idx = rng.integers(0, n, n)
        if y[idx].min() == y[idx].max():
            diffs[i] = 0.0
            continue
        diffs[i] = roc_auc_score(y[idx], p_new[idx]) - roc_auc_score(y[idx], p_old[idx])
    low, high = np.percentile(diffs, [2.5, 97.5])
    return float(diffs.mean()), float(low), float(high)

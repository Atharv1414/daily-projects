"""Drift monitoring with the population stability index (PSI).

PSI = sum over bins of (actual% - expected%) * ln(actual% / expected%). Rule of thumb used by
credit-risk teams: < 0.10 stable, 0.10-0.25 moderate shift, > 0.25 significant shift.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from .config import DriftThresholds
from .features import CATEGORICAL, NUMERIC, add_derived

Status = Literal["stable", "warn", "alert"]
EPSILON = 1e-4


@dataclass(frozen=True)
class FeatureDrift:
    feature: str
    psi: float
    missing_rate_reference: float
    missing_rate_current: float
    status: Status


def _psi_from_shares(expected: np.ndarray, actual: np.ndarray) -> float:
    expected = np.clip(expected, EPSILON, None)
    actual = np.clip(actual, EPSILON, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def psi_numeric(reference: np.ndarray, current: np.ndarray, bins: int = 10) -> float:
    reference = reference[~np.isnan(reference)]
    current = current[~np.isnan(current)]
    if len(reference) == 0 or len(current) == 0:
        return 0.0
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1)))
    if len(edges) < 2:
        return 0.0
    edges[0], edges[-1] = -np.inf, np.inf
    expected = np.histogram(reference, edges)[0] / len(reference)
    actual = np.histogram(current, edges)[0] / len(current)
    return _psi_from_shares(expected, actual)


def psi_categorical(reference: pd.Series, current: pd.Series) -> float:
    levels = sorted(set(reference.dropna().astype(str)) | set(current.dropna().astype(str)))
    expected = reference.astype(str).value_counts(normalize=True).reindex(levels, fill_value=0)
    actual = current.astype(str).value_counts(normalize=True).reindex(levels, fill_value=0)
    return _psi_from_shares(expected.to_numpy(), actual.to_numpy())


def classify(psi: float, thresholds: DriftThresholds) -> Status:
    if psi >= thresholds.psi_alert:
        return "alert"
    if psi >= thresholds.psi_warn:
        return "warn"
    return "stable"


def feature_drift(
    reference: pd.DataFrame, current: pd.DataFrame, thresholds: DriftThresholds
) -> list[FeatureDrift]:
    ref = add_derived(reference)
    cur = add_derived(current)
    results: list[FeatureDrift] = []
    for feature in NUMERIC:
        psi = psi_numeric(ref[feature].to_numpy(float), cur[feature].to_numpy(float))
        results.append(
            FeatureDrift(
                feature,
                round(psi, 4),
                round(float(ref[feature].isna().mean()), 4),
                round(float(cur[feature].isna().mean()), 4),
                classify(psi, thresholds),
            )
        )
    for feature in CATEGORICAL:
        psi = psi_categorical(ref[feature], cur[feature])
        results.append(FeatureDrift(feature, round(psi, 4), 0.0, 0.0, classify(psi, thresholds)))
    return results


def missing_rate_jumps(drifts: list[FeatureDrift], limit: float = 0.05) -> list[str]:
    return [d.feature for d in drifts if d.missing_rate_current - d.missing_rate_reference > limit]


def overall_status(drifts: list[FeatureDrift], prediction_psi: float, t: DriftThresholds) -> Status:
    statuses = [d.status for d in drifts] + [classify(prediction_psi, t)]
    if missing_rate_jumps(drifts):
        statuses.append("alert")
    for level in ("alert", "warn"):
        if level in statuses:
            return level  # type: ignore[return-value]
    return "stable"

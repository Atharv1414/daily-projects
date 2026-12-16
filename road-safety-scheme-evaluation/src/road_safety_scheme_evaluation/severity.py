"""Serious injuries: separates the schemes from a change in how the police recorded them."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import RECORDING_CHANGE
from .evaluate import Z


@dataclass(frozen=True)
class RecordingStep:
    """How much likelier a collision was to be called serious or fatal after the change."""

    share_before: float
    share_after: float
    ratio: float
    low: float
    high: float


def shares(panel: pd.DataFrame) -> pd.Series:
    none = panel[panel["phase"] == "none"].groupby("year")[["ksi", "collisions"]].sum()
    return none["ksi"] / none["collisions"]


def recording_step(panel: pd.DataFrame) -> RecordingStep:
    """Measured at untreated sites, so no scheme can be part of it."""
    none = panel[panel["phase"] == "none"]
    new = none["year"] >= RECORDING_CHANGE
    k0, n0 = none.loc[~new, ["ksi", "collisions"]].sum()
    k1, n1 = none.loc[new, ["ksi", "collisions"]].sum()
    ratio = (k1 / n1) / (k0 / n0)
    spread = np.exp(Z * np.sqrt(1 / k0 - 1 / n0 + 1 / k1 - 1 / n1))
    return RecordingStep(k0 / n0, k1 / n1, ratio, ratio / spread, ratio * spread)


def ksi_change(panel: pd.DataFrame, step: RecordingStep) -> dict[str, float]:
    """Killed-or-serious collisions per site per year at treated sites, as recorded and on one
    consistent footing (old years scaled up to the new recording)."""
    rows = panel[panel["phase"].isin(["before", "after"])].copy()
    old = rows["year"] < RECORDING_CHANGE
    rows["adjusted"] = rows["ksi"] * np.where(old, step.ratio, 1.0)
    mean = rows.groupby("phase")[["ksi", "adjusted"]].mean()
    return {
        "recorded_before": float(mean.loc["before", "ksi"]),
        "recorded_after": float(mean.loc["after", "ksi"]),
        "recorded_change": float(mean.loc["after", "ksi"] / mean.loc["before", "ksi"] - 1),
        "adjusted_change": float(
            mean.loc["after", "adjusted"] / mean.loc["before", "adjusted"] - 1
        ),
    }

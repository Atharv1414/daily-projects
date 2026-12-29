"""Splits that do not lie.

Two traps, both of which flatter a model badly on this data:

* **Batches.** Sixty welds from one batch share an operator, a machine, a wire reel and a shift. A
  random split puts near-copies either side of the line, and a model that has memorised the batch
  looks like a model that has learnt the process.
* **Time.** The shop changes. A model is used on next month's welds, so it has to be judged on
  welds laid after the ones it learnt from — including after the wire supplier changed.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import SplitSettings


@dataclass(frozen=True)
class Split:
    """Row positions, not weld ids, so they index straight into a design matrix."""

    train: np.ndarray
    calibration: np.ndarray
    test: np.ndarray

    def sizes(self) -> dict[str, int]:
        return {
            "train": int(self.train.size),
            "calibration": int(self.calibration.size),
            "test": int(self.test.size),
        }


def temporal_split(frame: pd.DataFrame, settings: SplitSettings, seed: int = 0) -> Split:
    """The last months are the future; the rest is split by batch into training and calibration.

    Calibration rows are held out by *batch*, not at random, so the conformal threshold is
    calibrated on welds the model has never seen a sibling of.
    """
    months = frame["month_index"].to_numpy()
    last_month = int(months.max())
    first_test_month = last_month - settings.test_months + 1

    test_mask = months >= first_test_month
    history = np.flatnonzero(~test_mask)

    batches = frame["batch_id"].to_numpy()[history]
    unique_batches = np.unique(batches)
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(unique_batches)
    held = int(round(len(shuffled) * settings.calibration_share))
    calibration_batches = set(shuffled[:held].tolist())

    is_calibration = np.array([batch in calibration_batches for batch in batches])
    return Split(
        train=history[~is_calibration],
        calibration=history[is_calibration],
        test=np.flatnonzero(test_mask),
    )


def random_split_for_comparison(
    frame: pd.DataFrame, test_share: float = 0.25, seed: int = 0
) -> Split:
    """A naive random split, kept only to show what it does to the numbers."""
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(frame))
    cut = int(len(frame) * (1 - test_share))
    train = order[:cut]
    calibration_cut = int(train.size * 0.7)
    return Split(
        train=train[:calibration_cut],
        calibration=train[calibration_cut:],
        test=order[cut:],
    )


def batch_groups(frame: pd.DataFrame, rows: np.ndarray) -> np.ndarray:
    """Batch ids for a set of rows, for grouped cross-validation."""
    return frame["batch_id"].to_numpy()[rows]

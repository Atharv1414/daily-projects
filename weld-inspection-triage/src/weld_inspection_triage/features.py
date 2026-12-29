"""Turning the weld log into a matrix, without letting the answer leak into it.

Two columns of the raw log must never reach a model: `true_probability`, which the shop cannot
know, and `is_defective`, which is what is being predicted. They are kept in the frame because the
experiments need them to reveal labels, so the feature builder names the columns it will use
rather than dropping the ones it will not — the safer way round.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import CATEGORICAL_COLUMNS, FEATURE_COLUMNS

#: Columns that would give the game away.
FORBIDDEN_COLUMNS: frozenset[str] = frozenset({"true_probability", "is_defective"})


@dataclass(frozen=True)
class FeatureMatrix:
    """A design matrix with its column names and the row ids it came from."""

    values: np.ndarray
    columns: tuple[str, ...]
    weld_ids: np.ndarray

    def __len__(self) -> int:
        return int(self.values.shape[0])

    def subset(self, rows: np.ndarray) -> FeatureMatrix:
        return FeatureMatrix(self.values[rows], self.columns, self.weld_ids[rows])


class FeatureBuilder:
    """Fits encoders and imputers on the training rows only, then applies them everywhere."""

    def __init__(self) -> None:
        self._medians: dict[str, float] = {}
        self._categories: dict[str, tuple[str, ...]] = {}
        self._columns: tuple[str, ...] = ()
        self._fitted = False

    def fit(self, frame: pd.DataFrame) -> FeatureBuilder:
        for column in FEATURE_COLUMNS:
            self._medians[column] = float(frame[column].median())
        for column in CATEGORICAL_COLUMNS:
            self._categories[column] = tuple(sorted(frame[column].astype(str).unique()))
        names: list[str] = list(FEATURE_COLUMNS)
        names += [
            f"{column}_missing"
            for column in ("gas_flow_l_min", "interpass_temp_c", "arc_stability")
        ]
        names.append("sensor_stuck")
        for column, values in self._categories.items():
            names += [f"{column}={value}" for value in values]
        self._columns = tuple(names)
        self._fitted = True
        return self

    def transform(self, frame: pd.DataFrame) -> FeatureMatrix:
        if not self._fitted:
            raise RuntimeError("the feature builder must be fitted on the training rows first")
        leaked = FORBIDDEN_COLUMNS.intersection(self._columns)
        if leaked:
            raise RuntimeError(f"a label column reached the design matrix: {sorted(leaked)}")

        blocks: list[np.ndarray] = []
        for column in FEATURE_COLUMNS:
            values = frame[column].to_numpy(dtype=float, copy=True)
            # Missing values are filled with the training median and flagged, because a sensor
            # dropout is itself information: dropouts cluster on the cell that needs a service.
            values = np.where(np.isnan(values), self._medians[column], values)
            blocks.append(values)

        for column in ("gas_flow_l_min", "interpass_temp_c", "arc_stability"):
            blocks.append(frame[column].isna().to_numpy(dtype=float))

        # A stuck channel reads zero volts at hundreds of amps, which is not a weld.
        stuck = (frame["current_a"].to_numpy() <= 0.0) | (frame["voltage_v"].to_numpy() <= 0.0)
        blocks.append(stuck.astype(float))

        for column, values in self._categories.items():
            column_values = frame[column].astype(str).to_numpy()
            for value in values:
                blocks.append((column_values == value).astype(float))

        matrix = np.column_stack(blocks)
        return FeatureMatrix(matrix, self._columns, frame["weld_id"].to_numpy())

    def fit_transform(self, frame: pd.DataFrame) -> FeatureMatrix:
        return self.fit(frame).transform(frame)

    @property
    def columns(self) -> tuple[str, ...]:
        return self._columns

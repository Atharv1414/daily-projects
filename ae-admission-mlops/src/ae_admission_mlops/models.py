"""The models: a triage-rule baseline and two learned candidates behind one interface."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

from .features import add_derived, labels, matrix, preprocessor

ModelKind = Literal["logistic", "gbm"]


class RiskModel(Protocol):
    name: str

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray: ...


@dataclass
class TriageBaseline:
    """What a nurse-in-charge rule of thumb would give: the historical admission rate for the
    patient's triage category and arrival mode (with Laplace smoothing)."""

    name: str = "triage-rule baseline"
    rates: dict[tuple[str, str], float] = field(default_factory=dict)
    fallback: float = 0.3

    def fit(self, frame: pd.DataFrame) -> TriageBaseline:
        data = add_derived(frame)
        y = labels(frame)
        self.fallback = float(y.mean())
        grouped = (
            pd.DataFrame({"t": data["triage_category"], "m": data["arrival_mode"], "y": y})
            .groupby(["t", "m"])["y"]
            .agg(["sum", "count"])
        )
        self.rates = {
            (str(t), str(m)): float((row["sum"] + 1) / (row["count"] + 2))
            for (t, m), row in grouped.iterrows()
        }
        return self

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        data = add_derived(frame)
        keys = zip(data["triage_category"], data["arrival_mode"], strict=True)
        return np.array([self.rates.get((str(t), str(m)), self.fallback) for t, m in keys])


@dataclass
class PlattCalibrator:
    """Logistic recalibration of raw scores on a held-out month (Platt scaling)."""

    model: LogisticRegression = field(default_factory=lambda: LogisticRegression(C=1e6))

    @staticmethod
    def _logit(p: np.ndarray) -> np.ndarray:
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, scores: np.ndarray, y: np.ndarray) -> PlattCalibrator:
        self.model.fit(self._logit(scores), y)
        return self

    def transform(self, scores: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(self._logit(scores))[:, 1]


@dataclass
class AdmissionModel:
    """A fitted preprocessing + classifier pipeline, optionally recalibrated."""

    kind: ModelKind
    pipeline: Pipeline
    calibrator: PlattCalibrator | None = None
    name: str = ""

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        raw = self.pipeline.predict_proba(matrix(frame))[:, 1]
        return self.calibrator.transform(raw) if self.calibrator else raw


def build_pipeline(kind: ModelKind, seed: int) -> Pipeline:
    if kind == "logistic":
        return Pipeline(
            [
                ("prep", preprocessor(scale_numeric=True)),
                ("clf", LogisticRegression(C=0.5, max_iter=2000)),
            ]
        )
    return Pipeline(
        [
            ("prep", preprocessor(scale_numeric=False)),
            (
                "clf",
                HistGradientBoostingClassifier(
                    max_iter=250,
                    learning_rate=0.06,
                    max_leaf_nodes=31,
                    l2_regularization=1.0,
                    early_stopping=False,
                    random_state=seed,
                ),
            ),
        ]
    )


def fit_model(
    kind: ModelKind, train: pd.DataFrame, calibration: pd.DataFrame | None, seed: int
) -> AdmissionModel:
    pipeline = build_pipeline(kind, seed)
    pipeline.fit(matrix(train), labels(train))
    model = AdmissionModel(kind=kind, pipeline=pipeline, name=kind)
    if kind == "gbm" and calibration is not None and len(calibration) > 0:
        raw = pipeline.predict_proba(matrix(calibration))[:, 1]
        model.calibrator = PlattCalibrator().fit(raw, labels(calibration))
    return model

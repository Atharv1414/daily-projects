"""The models, and the baselines they have to beat.

Everything a model does here is a probability per weld. What is done with that probability — a
threshold, a budget, a guarantee — is somebody else's module, which is what makes the comparisons
fair: the same scores go through the same decision rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


class Scorer(Protocol):
    """Anything that can give a weld a probability of being defective."""

    def fit(self, features: np.ndarray, labels: np.ndarray) -> Scorer: ...

    def predict_proba(self, features: np.ndarray) -> np.ndarray: ...


@dataclass
class GradientBoosted:
    """The working model: histogram gradient boosting, shallow enough for small label budgets."""

    max_iter: int = 220
    learning_rate: float = 0.07
    max_leaf_nodes: int = 15
    min_samples_leaf: int = 30
    l2_regularization: float = 1.0
    random_state: int = 0
    _model: HistGradientBoostingClassifier | None = None

    def fit(self, features: np.ndarray, labels: np.ndarray) -> GradientBoosted:
        self._model = HistGradientBoostingClassifier(
            max_iter=self.max_iter,
            learning_rate=self.learning_rate,
            max_leaf_nodes=self.max_leaf_nodes,
            min_samples_leaf=self.min_samples_leaf,
            l2_regularization=self.l2_regularization,
            early_stopping=False,
            random_state=self.random_state,
        )
        self._model.fit(features, labels)
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise RuntimeError("fit the model first")
        return self._model.predict_proba(features)[:, 1]


@dataclass
class PenalisedLogistic:
    """A linear baseline. It cannot see the interactions, which is exactly the point."""

    c: float = 0.3
    random_state: int = 0
    _model: Pipeline | None = None

    def fit(self, features: np.ndarray, labels: np.ndarray) -> PenalisedLogistic:
        self._model = Pipeline(
            [
                ("scale", StandardScaler()),
                (
                    "logit",
                    LogisticRegression(
                        C=self.c, max_iter=2000, random_state=self.random_state, solver="lbfgs"
                    ),
                ),
            ]
        )
        self._model.fit(features, labels)
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        if self._model is None:
            raise RuntimeError("fit the model first")
        return self._model.predict_proba(features)[:, 1]


@dataclass
class HeatInputRule:
    """What the shop does today: flag anything outside the welding procedure's heat-input window.

    No training, no data science, and a genuine competitor — if a model cannot beat the rule the
    engineers already wrote down, it has no business near the inspection booth.
    """

    column: str = "heat_input_kj_mm"
    low: float = 0.9
    high: float = 2.1
    columns: tuple[str, ...] = ()

    def fit(self, features: np.ndarray, labels: np.ndarray) -> HeatInputRule:
        del labels
        if not self.columns:
            raise RuntimeError("the rule needs the design matrix column names")
        return self

    def predict_proba(self, features: np.ndarray) -> np.ndarray:
        index = self.columns.index(self.column)
        heat = features[:, index]
        # Distance outside the window, squashed into a score so it can be thresholded like any
        # other. Inside the window every weld scores the same, which is the rule's weakness.
        outside = np.maximum(self.low - heat, 0.0) + np.maximum(heat - self.high, 0.0)
        return np.clip(0.02 + outside, 0.0, 1.0)


def committee(
    features: np.ndarray,
    labels: np.ndarray,
    size: int,
    seed: int,
) -> list[GradientBoosted]:
    """Bagged models for query-by-committee: each sees a bootstrap of the labelled pool."""
    rng = np.random.default_rng(seed)
    members: list[GradientBoosted] = []
    for index in range(size):
        rows = rng.integers(0, len(labels), size=len(labels))
        if labels[rows].sum() == 0 or labels[rows].sum() == len(rows):
            rows = np.arange(len(labels))  # A bootstrap with one class cannot be fitted.
        member = GradientBoosted(max_iter=90, random_state=seed * 100 + index)
        member.fit(features[rows], labels[rows])
        members.append(member)
    return members

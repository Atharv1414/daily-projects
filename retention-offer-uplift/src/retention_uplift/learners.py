"""Uplift learners, written out rather than imported so each step can be read and tested.

All of them answer the same question: how much does the offer change this customer's chance of
staying? None can be trained on the answer, because nobody is ever seen both with and without the
offer. They differ in how they get round that.

`y` is 1 if the customer stayed, `t` is 1 if they were offered the discount, and `propensity` is
the chance of being offered it, which a randomised pilot fixes by design.
"""

from __future__ import annotations

import inspect
from typing import Protocol, Self

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


class UpliftModel(Protocol):
    name: str

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self: ...

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        """Predicted change in the chance of staying."""
        ...

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        """Predicted chance of staying if left alone."""
        ...


def _classifier(seed: int) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=160,
        learning_rate=0.05,
        max_leaf_nodes=12,
        min_samples_leaf=150,
        l2_regularization=10.0,
        random_state=seed,
    )


def _effect_regressor(seed: int) -> HistGradientBoostingRegressor:
    # Effects are far noisier than outcomes, so this one is kept deliberately dull.
    return HistGradientBoostingRegressor(
        max_iter=120,
        learning_rate=0.04,
        max_leaf_nodes=8,
        min_samples_leaf=400,
        l2_regularization=50.0,
        random_state=seed,
    )


def _ridge_logistic(strength: float) -> LogisticRegression:
    """`strength` is the inverse penalty. scikit-learn 1.10 renamed C to alpha = 1 / C."""
    if "alpha" in inspect.signature(LogisticRegression).parameters:
        return LogisticRegression(alpha=1.0 / strength, max_iter=2_000)
    return LogisticRegression(C=strength, max_iter=2_000)


def _with_treatment(x: pd.DataFrame, t: np.ndarray | float) -> pd.DataFrame:
    return x.assign(offered=np.asarray(t, dtype=float))


class ChurnRisk:
    """Not an uplift model: the usual practice of ranking by risk of leaving.

    Trained on customers who were left alone. Its "uplift" is only a score to rank by.
    """

    name = "churn_risk"

    def __init__(self, seed: int = 0) -> None:
        self._model = _classifier(seed)

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        alone = t == 0
        self._model.fit(x[alone], y[alone])
        return self

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        return self._model.predict_proba(x)[:, 1]

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        return 1.0 - self.stay_without(x)


class LinearInteraction:
    """One logistic regression with an offer term for every feature. The simple uplift baseline."""

    name = "logistic"

    def __init__(self, strength: float = 0.02) -> None:
        self._prepare = make_pipeline(SimpleImputer(strategy="median"), StandardScaler())
        self._model = _ridge_logistic(strength)

    def _design(self, z: np.ndarray, t: np.ndarray) -> np.ndarray:
        # Half-codes the offer (-1/2, +1/2) so that the penalty treats both groups alike.
        s = (t - 0.5).reshape(-1, 1)
        return np.hstack([z, s, z * s])

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        self._model.fit(self._design(self._prepare.fit_transform(x), t), y)
        return self

    def _predict(self, x: pd.DataFrame, t: float) -> np.ndarray:
        z = self._prepare.transform(x)
        return self._model.predict_proba(self._design(z, np.full(len(x), t)))[:, 1]

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        return self._predict(x, 0.0)

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        return self._predict(x, 1.0) - self._predict(x, 0.0)


class SLearner:
    """One model with the offer as just another feature. Tends to shrink effects towards zero."""

    name = "s_learner"

    def __init__(self, seed: int = 0) -> None:
        self._model = _classifier(seed)

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        self._model.fit(_with_treatment(x, t), y)
        return self

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        return self._model.predict_proba(_with_treatment(x, np.zeros(len(x))))[:, 1]

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        with_offer = self._model.predict_proba(_with_treatment(x, np.ones(len(x))))[:, 1]
        return with_offer - self.stay_without(x)


class TLearner:
    """Two models, one per group, subtracted. Unbiased in spirit, but the errors of both add up."""

    name = "t_learner"

    def __init__(self, seed: int = 0) -> None:
        self._without = _classifier(seed)
        self._with = _classifier(seed + 1)

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        self._without.fit(x[t == 0], y[t == 0])
        self._with.fit(x[t == 1], y[t == 1])
        return self

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        return self._without.predict_proba(x)[:, 1]

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        return self._with.predict_proba(x)[:, 1] - self.stay_without(x)


class _CrossFitted:
    """Shared first stage: predictions for each customer from models that never saw them."""

    def __init__(self, propensity: float = 0.5, folds: int = 5, seed: int = 0) -> None:
        if not 0 < propensity < 1:
            raise ValueError("propensity must be strictly between 0 and 1")
        self.propensity = propensity
        self.folds = folds
        self.seed = seed
        self._t_learner = TLearner(seed)
        self._effect = _effect_regressor(seed)

    def _out_of_fold(
        self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        without, with_offer = np.empty(len(x)), np.empty(len(x))
        folds = StratifiedKFold(self.folds, shuffle=True, random_state=self.seed)
        for fit_rows, held_out in folds.split(x, 2 * t + y):
            model = TLearner(self.seed).fit(x.iloc[fit_rows], t[fit_rows], y[fit_rows])
            without[held_out] = model.stay_without(x.iloc[held_out])
            with_offer[held_out] = without[held_out] + model.uplift(x.iloc[held_out])
        return without, with_offer

    def stay_without(self, x: pd.DataFrame) -> np.ndarray:
        return self._t_learner.stay_without(x)

    def uplift(self, x: pd.DataFrame) -> np.ndarray:
        return self._effect.predict(x)


class RLearner(_CrossFitted):
    """Regresses what is left after removing the expected outcome on what is left of treatment."""

    name = "r_learner"

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        self._t_learner.fit(x, t, y)
        without, with_offer = self._out_of_fold(x, t, y)
        expected = self.propensity * with_offer + (1 - self.propensity) * without
        surprise = t - self.propensity
        self._effect.fit(x, (y - expected) / surprise, sample_weight=surprise**2)
        return self


class DRLearner(_CrossFitted):
    """Doubly robust: the two-model estimate plus a correction from each customer's own outcome."""

    name = "dr_learner"

    def fit(self, x: pd.DataFrame, t: np.ndarray, y: np.ndarray) -> Self:
        self._t_learner.fit(x, t, y)
        without, with_offer = self._out_of_fold(x, t, y)
        self._effect.fit(x, doubly_robust_scores(t, y, without, with_offer, self.propensity))
        return self


def doubly_robust_scores(
    t: np.ndarray,
    y: np.ndarray,
    without: np.ndarray,
    with_offer: np.ndarray,
    propensity: np.ndarray | float,
) -> np.ndarray:
    """One noisy but unbiased estimate of the effect per customer.

    Right on average if either the outcome predictions or the propensities are right.
    """
    return (
        with_offer
        - without
        + t * (y - with_offer) / propensity
        - (1 - t) * (y - without) / (1 - propensity)
    )


def candidate_models(folds: int, seed: int) -> list[UpliftModel]:
    return [
        LinearInteraction(),
        SLearner(seed),
        TLearner(seed),
        RLearner(folds=folds, seed=seed),
        DRLearner(folds=folds, seed=seed),
    ]

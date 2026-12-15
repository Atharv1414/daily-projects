"""What the old data would have said.

Before the pilot, agents decided who got an offer, and they picked people who sounded like they
were leaving. Comparing offered with not offered in that log mixes up the offer with the reasons
for making it. This module shows the size of the mistake and how far adjustment repairs it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.model_selection import StratifiedKFold

from retention_uplift.evaluation import Interval, mean_interval
from retention_uplift.learners import TLearner, doubly_robust_scores


def naive_difference(t: np.ndarray, y: np.ndarray) -> Interval:
    p1, p0 = y[t == 1].mean(), y[t == 0].mean()
    error = np.sqrt(p1 * (1 - p1) / (t == 1).sum() + p0 * (1 - p0) / (t == 0).sum())
    gap = p1 - p0
    return Interval(float(gap), float(gap - 1.96 * error), float(gap + 1.96 * error))


def adjusted_effect(
    x: pd.DataFrame, t: np.ndarray, y: np.ndarray, folds: int = 5, seed: int = 0
) -> Interval:
    """Doubly robust average effect with cross-fitted propensity and outcome models.

    Valid only if everything the agents reacted to is in the data. Nothing in the data can prove
    that, which is why the pilot was worth running.
    """
    propensity = np.empty(len(x))
    without, with_offer = np.empty(len(x)), np.empty(len(x))
    for fit, held in StratifiedKFold(folds, shuffle=True, random_state=seed).split(x, 2 * t + y):
        chance = HistGradientBoostingClassifier(
            max_iter=120, learning_rate=0.06, max_leaf_nodes=12, random_state=seed
        ).fit(x.iloc[fit], t[fit])
        propensity[held] = chance.predict_proba(x.iloc[held])[:, 1]
        model = TLearner(seed).fit(x.iloc[fit], t[fit], y[fit])
        without[held] = model.stay_without(x.iloc[held])
        with_offer[held] = without[held] + model.uplift(x.iloc[held])
    # Extreme weights let a handful of customers decide the answer.
    propensity = np.clip(propensity, 0.02, 0.98)
    return mean_interval(doubly_robust_scores(t, y, without, with_offer, propensity))

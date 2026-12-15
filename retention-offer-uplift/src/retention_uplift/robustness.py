"""Was it luck? Repeats the study on fresh pilots and compares the two ways of targeting.

Each repeat draws new customers, chooses a model and a churn-risk cut-off on its own validation
data, and is then scored with the known true effects.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from retention_uplift.cleaning import clean, split
from retention_uplift.config import Settings
from retention_uplift.evaluation import qini_curve
from retention_uplift.generator import generate_pilot
from retention_uplift.learners import ChurnRisk, candidate_models
from retention_uplift.pipeline import (
    Group,
    best_share,
    reference_profit,
    top_share,
    true_gain,
)
from retention_uplift.policy import expected_gain, policy_profit_terms, realised_profit


def one_repeat(settings: Settings) -> dict[str, object]:
    economics = settings.economics
    pilot = generate_pilot(settings.customers, settings.seed)
    table, _ = clean(pilot.raw)
    tables = split(table, settings.validation_share, settings.test_share, settings.seed)
    train, validation, test = (Group.of(tables[k]) for k in ("train", "validation", "test"))

    fitted = [
        m.fit(train.x, train.t, train.y) for m in candidate_models(settings.folds, settings.seed)
    ]
    chosen = max(
        fitted,
        key=lambda m: qini_curve(m.uplift(validation.x), validation.t, validation.y).coefficient,
    )
    risk = ChurnRisk(settings.seed).fit(train.x, train.t, train.y)
    terms = policy_profit_terms(
        np.ones(len(validation.y), dtype=bool),
        validation.t,
        realised_profit(validation.y, validation.t, validation.price, economics),
        *reference_profit(train, validation, economics, settings.seed + 2),
    )
    share = best_share(risk.uplift(validation.x), validation, terms)

    pool = Group.of(pd.concat([train.table, validation.table], ignore_index=True))
    chosen.fit(pool.x, pool.t, pool.y)
    risk.fit(pool.x, pool.t, pool.y)
    gain = true_gain(pilot.truth, test, economics)
    offer = (
        expected_gain(chosen.stay_without(test.x), chosen.uplift(test.x), test.price, economics) > 0
    )
    return {
        "seed": settings.seed,
        "model": chosen.name,
        "uplift_share": float(offer.mean()),
        "risk_share": share,
        "uplift_profit": float(np.where(offer, gain, 0).mean() * 1000),
        "risk_profit": float(
            np.where(top_share(risk.uplift(test.x), share), gain, 0).mean() * 1000
        ),
        "best_possible": float(np.maximum(gain, 0).mean() * 1000),
    }


def repeat_study(settings: Settings, repeats: int) -> pd.DataFrame:
    if repeats < 1:
        raise ValueError("at least one repeat is needed")
    return pd.DataFrame(
        [one_repeat(replace(settings, seed=settings.seed + 100 * (i + 1))) for i in range(repeats)]
    )

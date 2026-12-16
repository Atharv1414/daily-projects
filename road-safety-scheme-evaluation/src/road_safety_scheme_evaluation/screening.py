"""Where to build next: ranks untreated sites, and checks each ranking on later years."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .model import fit, posterior_risk

TRAIN = (2020, 2021, 2022)
TEST = (2023, 2024, 2025)


def rank_sites(panel: pd.DataFrame) -> pd.DataFrame:
    """Scores every untreated site on the training years and adds what happened next."""
    none = panel[panel["phase"] == "none"]
    train = none[none["year"].isin(TRAIN)].copy()
    test = none[none["year"].isin(TEST)]
    model = fit(train)
    train["predicted"] = model.predict(train)
    out = train.groupby("site_id").agg(
        kind=("kind", "first"), recent=("collisions", "sum"), model=("predicted", "sum")
    )
    risk, _ = posterior_risk(
        out["recent"].to_numpy(float), out["model"].to_numpy(float), model.alpha
    )
    out["bayes"] = out["model"] * risk
    # Collisions above normal for such a site: the part a scheme could hope to remove.
    out["excess"] = out["bayes"] - out["model"]
    out["later"] = test.groupby("site_id")["collisions"].sum()
    return out


def compare_rankings(ranked: pd.DataFrame, top: int) -> pd.DataFrame:
    """How well each score predicts the next three years, for all sites and for its own top list."""
    trend = ranked["later"].sum() / ranked["recent"].sum()
    rows = []
    for score in ("recent", "model", "bayes"):
        worst = ranked.sort_values(score, ascending=False, kind="stable").head(top)
        rows.append(
            {
                "score": score,
                "mean_error": float(np.abs(ranked["later"] - ranked[score] * trend).mean()),
                "top_expected": float(worst[score].sum() * trend),
                "top_later": int(worst["later"].sum()),
                "possible": int(ranked["later"].nlargest(top).sum()),
            }
        )
    return pd.DataFrame(rows)

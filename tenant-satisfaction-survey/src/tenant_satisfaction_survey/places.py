"""Which neighbourhoods are really the worst, and how sure can anyone be?"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .clean import Cleaned
from .model import Fit, cells, poststratify
from .world import YEARS

WORST = 3


def league(data: Cleaned, model: Fit, year: str = YEARS[1], seed: int = 0) -> pd.DataFrame:
    """The simple table and the modelled one side by side, worst first by the model."""
    kinds = cells(data.homes[data.homes["year"] == year])
    scores = poststratify(model.draws(4_000, seed), kinds, ["neighbourhood"])
    ranks = scores.rank(axis=0)
    got = data.answers[data.answers["year"] == year].groupby("neighbourhood")["satisfied"]
    table = pd.DataFrame(
        {
            "homes": kinds.groupby("neighbourhood")["homes"].sum(),
            "responses": got.size(),
            "simple": got.mean(),
            "modelled": scores.mean(axis=1),
            "low": scores.quantile(0.025, axis=1),
            "high": scores.quantile(0.975, axis=1),
            "rank_low": ranks.quantile(0.025, axis=1).astype(int),
            "rank_high": ranks.quantile(0.975, axis=1).astype(int),
            "chance_in_worst": (ranks <= WORST).mean(axis=1),
        }
    )
    return table.sort_values("modelled")


def shortlist(table: pd.DataFrame, confident: float = 0.8) -> dict[str, list[str]]:
    """Places it is safe to name, places that might belong, and the simple table's picks."""
    chance = table["chance_in_worst"]
    return {
        "named": list(table.index[chance >= confident]),
        "possible": list(table.index[(chance >= 0.1) & (chance < confident)]),
        "simple": list(table["simple"].nsmallest(WORST).index),
    }


def score_against(table: pd.DataFrame, truth: pd.Series) -> dict[str, float]:
    truth = truth.reindex(table.index)
    # The simple table is on the wrong level because of how people were asked. A league table
    # only needs the order and the gaps, so the average error is taken out before it is marked.
    simple = table["simple"] - table["simple"].mean() + truth.mean()
    worst = set(truth.nsmallest(WORST).index)
    return {
        "simple_error": float(np.sqrt(((simple - truth) ** 2).mean())),
        "modelled_error": float(np.sqrt(((table["modelled"] - truth) ** 2).mean())),
        "inside_interval": float(((truth >= table["low"]) & (truth <= table["high"])).mean()),
        "simple_hits": len(worst & set(table["simple"].nsmallest(WORST).index)),
        "modelled_hits": len(worst & set(table["modelled"].nsmallest(WORST).index)),
    }

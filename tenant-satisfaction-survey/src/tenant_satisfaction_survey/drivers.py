"""What would lift satisfaction most? Predictions for every home if its repairs had gone better."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .clean import Cleaned
from .model import Fit, cells, poststratify
from .world import YEARS

SCENARIOS = {
    "No repair left open past its target": {"still open": "on time"},
    "No repair finished late": {"late": "on time"},
    "Both": {"still open": "on time", "late": "on time"},
}


def gains(data: Cleaned, model: Fit, year: str = YEARS[1], seed: int = 0) -> pd.DataFrame:
    """Points gained on the headline figure, and how many homes each change touches.

    This is an association with age, home, place and mode held fixed. It is not proof of cause.
    """
    kinds = cells(data.homes[data.homes["year"] == year])
    draws = model.draws(4_000, seed)
    now = poststratify(draws, kinds, ["year"]).loc[year].to_numpy()
    rows = []
    for name, swap in SCENARIOS.items():
        better = kinds.assign(repair_state=kinds["repair_state"].replace(swap))
        gain = poststratify(draws, better, ["year"]).loc[year].to_numpy() - now
        touched = int(kinds.loc[kinds["repair_state"].isin(swap), "homes"].sum())
        low, high = np.quantile(gain, [0.025, 0.975])
        rows.append((name, touched, gain.mean(), low, high, gain.mean() / touched * 1000))
    return pd.DataFrame(
        rows, columns=["scenario", "homes", "gain", "low", "high", "gain_per_1000_homes"]
    ).set_index("scenario")


def by_state(data: Cleaned, model: Fit, year: str = YEARS[1], seed: int = 0) -> pd.DataFrame:
    """Predicted satisfaction by repair history, for the same mix of homes in every row."""
    kinds = cells(data.homes[data.homes["year"] == year])
    draws = model.draws(4_000, seed)
    rows = {}
    for state in ("none", "on time", "late", "still open"):
        p = poststratify(draws, kinds.assign(repair_state=state), ["year"]).loc[year].to_numpy()
        homes = int(kinds.loc[kinds["repair_state"] == state, "homes"].sum())
        rows[state] = (homes, p.mean(), *np.quantile(p, [0.025, 0.975]))
    return pd.DataFrame.from_dict(
        rows, orient="index", columns=["homes", "satisfied", "low", "high"]
    )

"""Repeats the whole survey in hundreds of made-up worlds, to see how often each method is right."""

from __future__ import annotations

import tempfile
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import pandas as pd

from .change import analyse
from .clean import load
from .messy import export
from .places import league, score_against
from .world import YEARS, Settings, build

# In "steady" worlds nothing changes: same repairs, no year effect. In "fall" worlds a lot does.
WORLDS = {
    "steady": {"year_effect": 0.0, "late_share": (0.20, 0.20)},
    "fall": {"year_effect": -0.22, "late_share": (0.20, 0.24)},
}
METHODS = {"raw": "raw_change", "weighted": "weighted_change", "adjusted": "adjusted_change"}


def one(job: tuple[str, int]) -> dict:
    kind, seed = job
    world = build(replace(Settings(), seed=seed, **WORLDS[kind]))
    with tempfile.TemporaryDirectory() as folder:
        export(world, Path(folder))
        data = load(Path(folder))
    result = analyse(data)
    truth = world.truth["change"]
    row: dict = {"world": kind, "seed": seed, "truth": truth}
    for name, attribute in METHODS.items():
        change = getattr(result, attribute)
        row[f"{name}_error"] = change.value - truth
        row[f"{name}_covers"] = change.low <= truth <= change.high
        row[f"{name}_says_fall"] = change.high < 0
    marks = score_against(league(data, result.model), world.truth["by_neighbourhood"].loc[YEARS[1]])
    return row | marks


def run(worlds_each: int = 200, first_seed: int = 1_000, workers: int | None = None):
    jobs = [(k, first_seed + i) for k in WORLDS for i in range(worlds_each)]
    if workers == 1:
        return pd.DataFrame([one(j) for j in jobs])
    with ProcessPoolExecutor(workers) as pool:
        return pd.DataFrame(pool.map(one, jobs, chunksize=4))


def summarise(runs: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in METHODS:
        steady, fall = (runs[runs["world"] == k] for k in WORLDS)
        rows.append(
            {
                "method": name,
                "average error (points)": runs[f"{name}_error"].mean() * 100,
                "interval holds the truth": runs[f"{name}_covers"].mean(),
                "false alarms": steady[f"{name}_says_fall"].mean(),
                "real falls caught": fall[f"{name}_says_fall"].mean(),
            }
        )
    return pd.DataFrame(rows).set_index("method")

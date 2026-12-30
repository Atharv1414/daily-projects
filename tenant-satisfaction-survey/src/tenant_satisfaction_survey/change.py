"""The main question: how much of the fall is real?"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .clean import Cleaned
from .model import Fit, cells, fit, poststratify
from .weights import Estimate, design_effect, difference, proportion, rake
from .world import YEARS

DRAWS = 2_000


def from_draws(values: np.ndarray, responses: int) -> Estimate:
    low, high = np.quantile(values, [0.025, 0.975])
    return Estimate(float(values.mean()), float(low), float(high), responses)


@dataclass
class ChangeResult:
    raw: dict[str, Estimate]
    weighted: dict[str, Estimate]
    adjusted: dict[str, Estimate]
    raw_change: Estimate
    weighted_change: Estimate
    adjusted_change: Estimate
    chance_real_fall: float
    chance_fall_over_three_points: float
    design_effects: dict[str, float]
    model: Fit
    trial: Estimate
    outside_trial_gap: float
    steps: pd.DataFrame


def trial_effect(answers: pd.DataFrame) -> Estimate:
    """Online minus phone, among people split at random. The one fair comparison in the data."""
    trial = answers[answers["in_trial"]]
    online = proportion(trial.loc[trial["mode"] == "online", "satisfied"])
    phone = proportion(trial.loc[trial["mode"] == "phone", "satisfied"])
    return difference(online, phone)


def analyse(data: Cleaned, seed: int = 0) -> ChangeResult:
    raw, weighted, effects = {}, {}, {}
    for year in YEARS:
        got = data.answers[data.answers["year"] == year]
        weights = rake(got, data.homes[data.homes["year"] == year])
        raw[year] = proportion(got["satisfied"])
        weighted[year] = proportion(got["satisfied"], weights)
        effects[year] = design_effect(weights)

    model = fit(data.answers)
    kinds = cells(data.homes)
    totals = poststratify(model.draws(DRAWS, seed), kinds, ["year"])
    before, after = (totals.loc[y].to_numpy() for y in YEARS)
    n = {y: raw[y].responses for y in YEARS}
    adjusted = {YEARS[0]: from_draws(before, n[YEARS[0]]), YEARS[1]: from_draws(after, n[YEARS[1]])}
    fall = after - before

    later = data.answers[data.answers["year"] == YEARS[1]]
    outside = later[~later["in_trial"]].groupby("mode")["satisfied"].mean()
    raw_change = difference(raw[YEARS[1]], raw[YEARS[0]])
    weighted_change = difference(weighted[YEARS[1]], weighted[YEARS[0]])
    adjusted_change = from_draws(fall, sum(n.values()))
    steps = pd.DataFrame(
        [
            ("Who answered", raw_change.value - weighted_change.value),
            ("How they were asked", weighted_change.value - adjusted_change.value),
            ("Change that is left", adjusted_change.value),
        ],
        columns=["part", "points"],
    )
    return ChangeResult(
        raw, weighted, adjusted, raw_change, weighted_change, adjusted_change,
        float((fall < 0).mean()), float((fall < -0.03).mean()), effects, model,
        trial_effect(data.answers), float(outside["online"] - outside["phone"]), steps,
    )  # fmt: skip

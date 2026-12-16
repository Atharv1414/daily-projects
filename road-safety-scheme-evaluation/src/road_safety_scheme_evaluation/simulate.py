"""Marks the methods on many invented counties where the true effect is known."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from .clean import build_panel
from .config import SCHEMES, YEARS, World
from .evaluate import METHODS, effect, estimate, site_table, untreated_model
from .generate import Truth, simulate
from .model import fit


def panel_from_truth(truth: Truth) -> pd.DataFrame:
    """The panel with no recording faults, so only the methods are being tested."""
    site, year = np.nonzero(truth.counts)
    repeat = truth.counts[site, year]
    matched = pd.DataFrame(
        {
            "site_id": np.repeat(truth.sites["site_id"].to_numpy()[site], repeat),
            "year": np.repeat(np.array(YEARS)[year], repeat),
            "severity": "Slight",
        }
    )
    sites = truth.sites.drop(columns=["major_flow", "minor_flow"])
    return build_panel(sites, truth.traffic, truth.schemes, matched)


def true_overall(sites: pd.DataFrame) -> float:
    """The overall effect these schemes should have: the type effects, weighted by exposure."""
    effects = sites["scheme"].map({s.name: s.true_effect for s in SCHEMES})
    return float(np.average(effects, weights=sites["expected_after"]))


def run(worlds: int, base: World, first_seed: int = 1_000) -> pd.DataFrame:
    rows = []
    for seed in range(first_seed, first_seed + worlds):
        panel = panel_from_truth(simulate(replace(base, seed=seed)))
        model = untreated_model(panel)
        sites = site_table(panel, model)
        truth = true_overall(sites)
        found = {m: estimate(sites, panel, m) for m in METHODS}
        # A common shortcut: fit only on sites that never had a scheme.
        short = site_table(panel, fit(panel[panel["phase"] == "none"]))
        expected = float(short["expected_after"].sum())
        variance = float(short["expected_variance"].sum()) / expected**2
        found["bayes_untreated_only"] = effect(
            float(short["after"].sum()), expected, variance, len(short)
        )
        for method, e in found.items():
            rows.append(
                {
                    "seed": seed,
                    "method": method,
                    "truth": truth,
                    "ratio": e.ratio,
                    "covered": e.covers(truth),
                }
            )
    return pd.DataFrame(rows)


def summarise(runs: pd.DataFrame) -> pd.DataFrame:
    runs = runs.assign(error=runs["ratio"] - runs["truth"])
    grouped = runs.groupby("method", sort=False)
    return pd.DataFrame(
        {
            "true_effect": grouped["truth"].mean(),
            "average_estimate": grouped["ratio"].mean(),
            "bias": grouped["error"].mean(),
            "spread": grouped["error"].std(),
            "coverage": grouped["covered"].mean(),
            "worlds": grouped.size(),
        }
    ).reset_index()

"""A multilevel logistic model, written out: who is satisfied, given who they are and how asked.

Neighbourhoods are pulled towards the average by an amount the data decides, which is what stops a
place with 40 replies from topping or tailing a league table by luck.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .world import AGE_BANDS, NEIGHBOURHOODS, REPAIR_STATES, YEARS

FIXED = (
    ["intercept", "year two", "online"]
    + [f"age {a}" for a in AGE_BANDS if a != "50-64"]
    + [f"repair {r}" for r in REPAIR_STATES if r != "none"]
    + ["sheltered", "flat", "bungalow", "has email"]
)
GROUPS = [f"place {n}" for n in NEIGHBOURHOODS] + [f"place {n}, year two" for n in NEIGHBOURHOODS]
WEAK_PRIOR_SD = 2.5  # on fixed effects: only rules out absurd values


def design(frame: pd.DataFrame, online: np.ndarray | bool | None = None) -> np.ndarray:
    """One row per person. `online` overrides how they were asked, for "what if" answers."""
    n = len(frame)
    second = (frame["year"] == YEARS[1]).to_numpy(float)
    if online is None:
        online = (frame["mode"] == "online").to_numpy()
    asked = np.broadcast_to(np.asarray(online, float), n)
    columns = [np.ones(n), second, asked]
    columns += [(frame["age_band"] == a).to_numpy(float) for a in AGE_BANDS if a != "50-64"]
    columns += [(frame["repair_state"] == r).to_numpy(float) for r in REPAIR_STATES if r != "none"]
    columns += [
        (frame["tenure"] == "sheltered").to_numpy(float),
        (frame["home_type"] == "flat").to_numpy(float),
        (frame["home_type"] == "bungalow").to_numpy(float),
        frame["has_email"].to_numpy(float),
    ]
    place = np.eye(len(NEIGHBOURHOODS))[
        pd.Categorical(frame["neighbourhood"], NEIGHBOURHOODS).codes
    ]
    return np.column_stack([*columns, place, place * second[:, None]])


@dataclass
class Fit:
    coefficients: np.ndarray
    covariance: np.ndarray
    spread: tuple[float, float]  # between places, and between places in how they changed

    def draws(self, n: int, seed: int = 0) -> np.ndarray:
        """Plausible versions of the truth, from the normal approximation at the best fit."""
        rng = np.random.default_rng(seed)
        root = np.linalg.cholesky(self.covariance)
        return self.coefficients + rng.standard_normal((n, len(self.coefficients))) @ root.T

    def named(self, name: str) -> tuple[float, float]:
        i = (FIXED + GROUPS).index(name)
        return float(self.coefficients[i]), float(np.sqrt(self.covariance[i, i]))


def fit(answers: pd.DataFrame, rounds: int = 60) -> Fit:
    """Newton steps for the coefficients inside EM steps for the two spreads."""
    x, y = design(answers), answers["satisfied"].to_numpy(float)
    places = len(NEIGHBOURHOODS)
    k = len(FIXED)
    first, second = slice(k, k + places), slice(k + places, k + 2 * places)
    beta = np.zeros(x.shape[1])
    variance = np.array([0.1, 0.02])
    for _ in range(rounds):
        precision = np.concatenate(
            [
                np.full(k, WEAK_PRIOR_SD**-2),
                np.full(places, 1 / variance[0]),
                np.full(places, 1 / variance[1]),
            ]
        )
        beta, covariance = _newton(x, y, beta, precision)
        spread = np.diag(covariance)
        updated = np.array(
            [(beta[part] ** 2 + spread[part]).mean() for part in (first, second)]
        ).clip(1e-4)
        if np.abs(np.log(updated / variance)).max() < 1e-3:
            break
        variance = updated
    return Fit(beta, covariance, (float(np.sqrt(variance[0])), float(np.sqrt(variance[1]))))


def _newton(x, y, beta, precision, steps: int = 30):
    for _ in range(steps):
        p = 1 / (1 + np.exp(-(x @ beta)))
        gradient = x.T @ (y - p) - precision * beta
        information = (x * (p * (1 - p))[:, None]).T @ x + np.diag(precision)
        step = np.linalg.solve(information, gradient)
        beta = beta + step
        if np.abs(step).max() < 1e-8:
            break
    p = 1 / (1 + np.exp(-(x @ beta)))
    information = (x * (p * (1 - p))[:, None]).T @ x + np.diag(precision)
    return beta, np.linalg.inv(information)


CELL = ["year", "neighbourhood", "tenure", "home_type", "age_band", "has_email", "repair_state"]


def cells(homes: pd.DataFrame) -> pd.DataFrame:
    """Every kind of household on the register, and how many there are."""
    return homes.groupby(CELL, observed=True).size().rename("homes").reset_index()


def poststratify(
    draws: np.ndarray, kinds: pd.DataFrame, by: list[str], online: bool = False
) -> pd.DataFrame:
    """Predicts every home on the register as if all had been asked one way, then adds them up.

    Returns one column per draw, so any comparison made from it carries its own uncertainty.
    """
    p = 1 / (1 + np.exp(-(design(kinds, online=online) @ draws.T)))
    weight = kinds["homes"].to_numpy(float)
    keys = kinds.groupby(by, sort=True, observed=True).ngroup().to_numpy()
    labels = kinds[by].drop_duplicates().sort_values(by)
    totals = np.zeros((len(labels), p.shape[1]))
    np.add.at(totals, keys, p * weight[:, None])
    index = pd.MultiIndex.from_frame(labels) if len(by) > 1 else pd.Index(labels[by[0]], name=by[0])
    return pd.DataFrame(totals / np.bincount(keys, weight)[:, None], index=index)

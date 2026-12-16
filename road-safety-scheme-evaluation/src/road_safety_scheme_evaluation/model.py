"""A collision model with a hidden risk for every site, fitted by maximum likelihood.

Yearly collisions at a site are Poisson with mean mu * u. mu depends on traffic, layout and year.
u is everything else about the site: sight lines, surface, drivers. It has a gamma distribution
with mean 1 and variance alpha.

Because u is shared by all of a site's years, it can be integrated out exactly, and its estimate
after seeing the site's record is a weighted average of that record and the model. That average is
the empirical Bayes estimate road-safety engineers use (Hauer, 1997).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import digamma, gammaln

from .config import KINDS, YEARS


class FitError(RuntimeError):
    """The model did not converge, so nothing that depends on it can be trusted."""


@dataclass(frozen=True)
class SafetyModel:
    names: tuple[str, ...]
    beta: np.ndarray
    alpha: float
    log_likelihood: float

    def predict(self, panel: pd.DataFrame) -> np.ndarray:
        """Expected collisions for an average site like this one, in this year."""
        return np.exp(design(panel)[0] @ self.beta)

    def coefficients(self) -> dict[str, float]:
        return dict(zip(self.names, map(float, self.beta), strict=True))


def design(panel: pd.DataFrame) -> tuple[np.ndarray, tuple[str, ...]]:
    """The inputs to the model: log traffic, layout, setting and a level for each year."""
    junction = (panel["kind"] != "link").to_numpy(float)
    minor = np.log(np.maximum(panel["minor_flow"].to_numpy(float), 50) / 2_000)
    columns = {
        "constant": np.ones(len(panel)),
        "log major flow": np.log(panel["major_flow"].to_numpy(float) / 8_000),
        "log minor flow": junction * minor,
        "rural": panel["rural"].to_numpy(float),
        "50 mph or more": (panel["speed_limit"] >= 50).to_numpy(float),
    }
    for kind in KINDS[1:]:
        columns[kind] = (panel["kind"] == kind).to_numpy(float)
    for year in YEARS[1:]:
        columns[str(year)] = (panel["year"] == year).to_numpy(float)
    return np.column_stack(list(columns.values())), tuple(columns)


def fit(panel: pd.DataFrame) -> SafetyModel:
    """Fits the model to every site-year given. Pass only years without a scheme in place.

    Sites that were treated later should be included for their earlier years. Leaving them out
    would remove the worst sites on purpose and make the rest look like the whole county.
    Including them is safe: which years are missing depends only on counts the model has seen.
    """
    x, names = design(panel)
    keep = x.any(axis=0)
    y = panel["collisions"].to_numpy(float)
    site, _ = pd.factorize(panel["site_id"])
    sites = int(site.max()) + 1
    total = np.bincount(site, y, sites)
    used = x[:, keep]

    def objective(theta: np.ndarray) -> tuple[float, np.ndarray]:
        shape = np.exp(-theta[-1])  # 1 / alpha
        eta = np.clip(used @ theta[:-1], -20, 20)
        mu = np.exp(eta)
        expected = np.bincount(site, mu, sites)
        value = (
            y @ eta
            + np.sum(gammaln(total + shape) - gammaln(shape))
            + sites * shape * np.log(shape)
            - np.sum((total + shape) * np.log(expected + shape))
        )
        weight = (total + shape) / (expected + shape)
        slope_beta = used.T @ (y - mu * weight[site])
        slope_shape = np.sum(
            digamma(total + shape)
            - digamma(shape)
            + np.log(shape)
            + 1
            - np.log(expected + shape)
            - weight
        )
        return -value / sites, -np.append(slope_beta, -shape * slope_shape) / sites

    start = np.zeros(int(keep.sum()) + 1)
    start[0] = np.log(max(y.mean(), 1e-3))
    start[-1] = np.log(0.5)
    result = minimize(objective, start, jac=True, method="L-BFGS-B", options={"maxiter": 500})
    if not result.success or not np.isfinite(result.fun):
        raise FitError(f"model did not converge: {result.message}")
    beta = np.zeros(len(names))
    beta[keep] = result.x[:-1]
    return SafetyModel(names, beta, float(np.exp(result.x[-1])), float(-result.fun * sites))


def posterior_risk(
    observed: np.ndarray, predicted: np.ndarray, alpha: float
) -> tuple[np.ndarray, np.ndarray]:
    """Mean and variance of a site's hidden risk, given its record and what the model expected."""
    shape = 1 / alpha
    mean = (observed + shape) / (predicted + shape)
    return mean, mean / (predicted + shape)

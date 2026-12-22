"""Is the model any good, is it honest about risk, and would it help a discharge team?"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.stats import rankdata

from .model import sigmoid


def auroc(y: np.ndarray, score: np.ndarray) -> float:
    """Chance that a patient who came back was ranked above one who didn't. Ties count half."""
    positives = int(y.sum())
    negatives = len(y) - positives
    if positives == 0 or negatives == 0:
        return float("nan")
    ranks = rankdata(score)
    return float((ranks[y == 1].sum() - positives * (positives + 1) / 2) / (positives * negatives))


def capture_rate(y: np.ndarray, score: np.ndarray, share: float = 0.1) -> float:
    """Of the patients who came back, how many were in the top `share` by risk. Expected value
    when the cut falls among equal scores, so a coarse points score gets a fair hearing."""
    if y.sum() == 0:
        return float("nan")
    places = share * len(y)
    cut = np.sort(score)[::-1][min(int(np.ceil(places)), len(y)) - 1]
    above, level = score > cut, score == cut
    fraction = (places - above.sum()) / level.sum()
    return float((y[above].sum() + fraction * y[level].sum()) / y.sum())


def fit_recalibration(
    y: np.ndarray, logits: np.ndarray, prior: float = 20.0
) -> tuple[float, float]:
    """Slope and intercept that make a model's risks match one trust's outcomes (Platt scaling).

    A penalty worth `prior` patients pulls small trusts towards "leave it alone" (1, 0).
    """
    slope, intercept = 1.0, 0.0
    design = np.column_stack([logits, np.ones(len(y))])
    for _ in range(50):
        p = sigmoid(design @ [slope, intercept])
        gradient = design.T @ (p - y) + prior * np.array([slope - 1, intercept])
        hessian = (design * (p * (1 - p))[:, None]).T @ design + prior * np.eye(2)
        step = np.linalg.solve(hessian, gradient)
        slope, intercept = slope - step[0], intercept - step[1]
        if np.abs(step).max() < 1e-9:
            break
    return float(slope), float(intercept)


def calibration_error(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    """Mean gap between predicted and actual rates over equal-sized risk groups."""
    order = np.argsort(p, kind="stable")
    gaps = [
        len(part) * abs(p[part].mean() - y[part].mean())
        for part in np.array_split(order, bins)
        if len(part)
    ]
    return float(sum(gaps) / len(y))


@dataclass(frozen=True)
class Difference:
    estimate: float
    low: float
    high: float

    @property
    def clear(self) -> bool:
        return self.low > 0 or self.high < 0


def auroc_difference(
    y: np.ndarray, first: np.ndarray, second: np.ndarray, seed: int = 0, draws: int = 1000
) -> Difference:
    """first - second with a 95% interval, resampling patients so both face the same ones."""
    rng = np.random.default_rng(seed)
    results = []
    for _ in range(draws):
        pick = rng.integers(0, len(y), len(y))
        results.append(auroc(y[pick], first[pick]) - auroc(y[pick], second[pick]))
    low, high = np.nanpercentile(results, [2.5, 97.5])
    return Difference(auroc(y, first) - auroc(y, second), float(low), float(high))

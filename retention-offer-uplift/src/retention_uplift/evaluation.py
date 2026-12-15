"""Judging uplift models on customers they have not seen.

The true effect on one person is never observed, so ordinary accuracy does not exist here. What can
be measured is groups: rank people by predicted uplift, then compare offered with not offered
among the top of the ranking.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class QiniCurve:
    share: np.ndarray  # share of customers targeted, from 0 to 1
    kept: np.ndarray  # extra customers kept per 1,000 in the base

    @property
    def coefficient(self) -> float:
        """Area between the curve and a straight line to its end (random targeting)."""
        return float(np.trapezoid(self.kept - self.share * self.kept[-1], self.share))


def qini_curve(score: np.ndarray, t: np.ndarray, y: np.ndarray, points: int = 201) -> QiniCurve:
    """Extra customers kept if the top share by `score` is targeted.

    Ties are broken at random but repeatably. Sorting them by position would let the order of the
    file leak into the result.
    """
    n = len(score)
    jitter = np.random.default_rng(0).random(n)
    order = np.lexsort((jitter, -score))
    t, y = t[order], y[order]
    offered, control = np.cumsum(t), np.cumsum(1 - t)
    kept_offered, kept_control = np.cumsum(t * y), np.cumsum((1 - t) * y)
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = np.where(
            (offered > 0) & (control > 0), kept_offered / offered - kept_control / control, 0.0
        )
    targeted = np.arange(1, n + 1)
    curve = np.concatenate([[0.0], gap * targeted / n * 1000])
    share = np.linspace(0, 1, points)
    return QiniCurve(share=share, kept=curve[np.round(share * n).astype(int)])


@dataclass(frozen=True)
class Interval:
    estimate: float
    low: float
    high: float

    def __str__(self) -> str:
        return f"{self.estimate:,.2f} [{self.low:,.2f}, {self.high:,.2f}]"


def mean_interval(terms: np.ndarray, scale: float = 1.0) -> Interval:
    """Mean with a 95% interval from the normal approximation, safe at tens of thousands of rows."""
    mean = terms.mean() * scale
    margin = 1.96 * terms.std(ddof=1) / np.sqrt(len(terms)) * scale
    return Interval(float(mean), float(mean - margin), float(mean + margin))


def bootstrap_qini(
    scores: dict[str, np.ndarray],
    t: np.ndarray,
    y: np.ndarray,
    rounds: int,
    seed: int,
    against: str,
) -> pd.DataFrame:
    """Qini coefficients with 95% intervals, and the paired difference from `against`.

    Every model is scored on the same resampled customers, so the luck they share cancels out of
    the difference. Comparing two separate intervals by eye would hide real gaps.
    """
    rng = np.random.default_rng(seed)
    draws = {name: np.empty(rounds) for name in scores}
    n = len(t)
    for r in range(rounds):
        rows = rng.integers(0, n, n)
        for name, score in scores.items():
            draws[name][r] = qini_curve(score[rows], t[rows], y[rows]).coefficient
    rows = []
    for name, score in scores.items():
        difference = draws[name] - draws[against]
        low, high = np.percentile(draws[name], [2.5, 97.5])
        d_low, d_high = np.percentile(difference, [2.5, 97.5])
        rows.append(
            {
                "model": name,
                "qini": qini_curve(score, t, y).coefficient,
                "low": low,
                "high": high,
                f"gain_over_{against}": difference.mean(),
                "gain_low": d_low,
                "gain_high": d_high,
            }
        )
    return pd.DataFrame(rows)


def uplift_by_band(
    predicted: np.ndarray, t: np.ndarray, y: np.ndarray, bands: int = 10
) -> pd.DataFrame:
    """Predicted against measured uplift in equal-sized bands, highest predicted first."""
    order = np.argsort(-predicted, kind="stable")
    rows = []
    for band, members in enumerate(np.array_split(order, bands), start=1):
        offered, control = members[t[members] == 1], members[t[members] == 0]
        p1, p0 = y[offered].mean(), y[control].mean()
        error = np.sqrt(p1 * (1 - p1) / len(offered) + p0 * (1 - p0) / len(control))
        rows.append(
            {
                "band": band,
                "customers": len(members),
                "predicted": predicted[members].mean(),
                "measured": p1 - p0,
                "low": p1 - p0 - 1.96 * error,
                "high": p1 - p0 + 1.96 * error,
                "churn_if_left_alone": 1 - p0,
            }
        )
    return pd.DataFrame(rows)


def calibration_slope(predicted: np.ndarray, t: np.ndarray, y: np.ndarray) -> float:
    """1.0 means predicted differences between customers are the right size, below 1 that they are
    exaggerated. Slope of the unbiased per-customer effect on the prediction."""
    effect = y * t / 0.5 - y * (1 - t) / 0.5
    centred = predicted - predicted.mean()
    spread = float((centred**2).sum())
    return float((centred * effect).sum() / spread) if spread > 0 else float("nan")


def against_truth(predicted: np.ndarray, true_uplift: np.ndarray) -> dict[str, float]:
    """Only possible because the data is synthetic. Never used to choose a model."""
    return {
        "rmse_points": float(np.sqrt(np.mean((predicted - true_uplift) ** 2)) * 100),
        "rank_correlation": float(
            pd.Series(predicted).corr(pd.Series(true_uplift), method="spearman")
        ),
    }

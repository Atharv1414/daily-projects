"""Turning a probability into a promise.

A model that scores welds does not by itself answer the question the quality manager has to sign
off: *how many defective welds will go out unchecked?* A threshold picked on a validation set
gives an estimate of that, not a guarantee — and the estimate is optimistic exactly when the
calibration set is small, which is when it is used.

Conformal risk control (Bates, Angelopoulos and co-authors' RCPS) gives the guarantee instead.
For every candidate threshold the empirical miss rate on a held-out calibration set is turned into
an upper confidence bound, and the chosen threshold is the one that inspects the fewest welds
while keeping that bound under the limit. The promise then holds with probability 1 - delta over
the calibration draw, under exchangeability — and the drift experiment shows what happens when
exchangeability fails, which it eventually does on a shop floor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np


def hoeffding_upper_bound(mean: float, n: int, delta: float) -> float:
    """One-sided Hoeffding bound on a mean of values in [0, 1]."""
    if n <= 0:
        return 1.0
    return float(min(1.0, mean + math.sqrt(math.log(1.0 / delta) / (2.0 * n))))


def wilson_upper_bound(successes: float, n: int, delta: float) -> float:
    """Wilson score upper bound for a proportion.

    Tighter than Hoeffding for the small, skewed counts this problem produces — the calibration
    set holds a few hundred defects, not a few thousand — and still a bound rather than an
    estimate. It is the one used by default; Hoeffding is kept for comparison and for tests.
    """
    if n <= 0:
        return 1.0
    z = _normal_quantile(1.0 - delta)
    p = successes / n
    denominator = 1.0 + z * z / n
    centre = p + z * z / (2.0 * n)
    spread = z * math.sqrt(p * (1.0 - p) / n + z * z / (4.0 * n * n))
    return float(min(1.0, (centre + spread) / denominator))


def _normal_quantile(p: float) -> float:
    """Inverse standard normal, by bisection on erf. Avoids a SciPy dependency for one number."""
    low, high = -10.0, 10.0
    for _ in range(200):
        middle = (low + high) / 2.0
        if 0.5 * (1.0 + math.erf(middle / math.sqrt(2.0))) < p:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


@dataclass(frozen=True)
class RiskThreshold:
    """A threshold with the promise that was made about it."""

    threshold: float
    max_miss_rate: float
    delta: float
    #: Miss rate measured on the calibration set at this threshold.
    calibration_miss_rate: float
    #: The upper confidence bound on it: the number the promise is made on.
    bound: float
    #: Share of welds this threshold sends for inspection, on the calibration set.
    calibration_inspection_rate: float
    #: True when no threshold could meet the limit and everything is inspected.
    inspects_everything: bool = False


def control_miss_rate(
    scores: np.ndarray,
    labels: np.ndarray,
    *,
    max_miss_rate: float,
    delta: float,
    bound: str = "wilson",
    grid: int = 400,
) -> RiskThreshold:
    """Pick the laziest threshold whose *bounded* miss rate is still under the limit.

    A weld is inspected when its score is at or above the threshold. A miss is a defective weld
    that was not inspected, so the risk is the false negative rate among defects, and raising the
    threshold can only increase it: the risk is monotone in the threshold, which is what lets a
    single pass over a grid find the largest safe one.
    """
    if scores.shape != labels.shape:
        raise ValueError("scores and labels must line up")
    bound_fn = {"wilson": wilson_upper_bound, "hoeffding": _hoeffding_for_counts}[bound]

    defects = labels.astype(bool)
    n_defects = int(defects.sum())
    if n_defects == 0:
        # Nothing to be wrong about yet: inspect everything rather than promise anything.
        return RiskThreshold(
            threshold=0.0,
            max_miss_rate=max_miss_rate,
            delta=delta,
            calibration_miss_rate=0.0,
            bound=1.0,
            calibration_inspection_rate=1.0,
            inspects_everything=True,
        )

    candidates = np.unique(
        np.concatenate([[0.0], np.quantile(scores, np.linspace(0, 1, grid)), [1.0 + 1e-9]])
    )
    best: RiskThreshold | None = None
    for threshold in candidates:
        inspected = scores >= threshold
        missed = int((defects & ~inspected).sum())
        miss_rate = missed / n_defects
        upper = bound_fn(missed, n_defects, delta)
        if upper <= max_miss_rate:
            best = RiskThreshold(
                threshold=float(threshold),
                max_miss_rate=max_miss_rate,
                delta=delta,
                calibration_miss_rate=miss_rate,
                bound=float(upper),
                calibration_inspection_rate=float(inspected.mean()),
            )
        else:
            break  # Risk only rises from here: the previous threshold is the laziest safe one.

    if best is None:
        return RiskThreshold(
            threshold=0.0,
            max_miss_rate=max_miss_rate,
            delta=delta,
            calibration_miss_rate=0.0,
            bound=float(bound_fn(0, n_defects, delta)),
            calibration_inspection_rate=1.0,
            inspects_everything=True,
        )
    return best


def _hoeffding_for_counts(successes: float, n: int, delta: float) -> float:
    return hoeffding_upper_bound(successes / n if n else 1.0, n, delta)


def naive_threshold(scores: np.ndarray, labels: np.ndarray, *, max_miss_rate: float) -> float:
    """What most teams do: take the threshold whose *measured* miss rate just meets the target.

    No bound, no confidence. It is included because the difference between this and the controlled
    threshold is the entire argument for doing the harder thing.
    """
    defects = labels.astype(bool)
    if defects.sum() == 0:
        return 0.0
    defect_scores = np.sort(scores[defects])
    index = int(math.floor(max_miss_rate * defect_scores.size))
    index = min(index, defect_scores.size - 1)
    return float(defect_scores[index])


@dataclass(frozen=True)
class GroupThresholds:
    """One threshold per group, so the promise holds for each of them and not just on average."""

    thresholds: dict[str, RiskThreshold]
    fallback: RiskThreshold

    def threshold_for(self, group: str) -> float:
        return self.thresholds.get(group, self.fallback).threshold

    def apply(self, scores: np.ndarray, groups: np.ndarray) -> np.ndarray:
        """Which welds to inspect."""
        cutoffs = np.array([self.threshold_for(str(group)) for group in groups])
        return scores >= cutoffs


def control_miss_rate_by_group(
    scores: np.ndarray,
    labels: np.ndarray,
    groups: np.ndarray,
    *,
    max_miss_rate: float,
    delta: float,
    min_defects: int = 40,
) -> GroupThresholds:
    """Mondrian conformal risk control: calibrate within each group separately.

    A marginal guarantee can be met while a particular group — thick butt joints on the night
    shift, say — is missed far more often than the limit, because the easy groups carry the
    average. Groups with too few defects to calibrate on fall back to the marginal threshold,
    which is the honest answer rather than a promise made on nine welds.
    """
    fallback = control_miss_rate(scores, labels, max_miss_rate=max_miss_rate, delta=delta)
    thresholds: dict[str, RiskThreshold] = {}
    for group in np.unique(groups):
        mask = groups == group
        if int(labels[mask].sum()) < min_defects:
            continue
        thresholds[str(group)] = control_miss_rate(
            scores[mask], labels[mask], max_miss_rate=max_miss_rate, delta=delta
        )
    return GroupThresholds(thresholds=thresholds, fallback=fallback)


def measure_miss_rate(
    scores: np.ndarray, labels: np.ndarray, threshold: float
) -> tuple[float, float]:
    """Realised miss rate among defects, and the share of welds inspected."""
    inspected = scores >= threshold
    defects = labels.astype(bool)
    if defects.sum() == 0:
        return 0.0, float(inspected.mean())
    missed = float((defects & ~inspected).sum()) / float(defects.sum())
    return missed, float(inspected.mean())

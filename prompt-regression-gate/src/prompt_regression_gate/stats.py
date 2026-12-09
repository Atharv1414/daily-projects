"""Small, dependency-light statistics for comparing two runs on the same cases."""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np


def paired_bootstrap(
    deltas: Sequence[float], n_boot: int = 4000, alpha: float = 0.05, seed: int = 0
) -> tuple[float, float, float]:
    """Mean of paired per-case differences with a percentile bootstrap interval.

    Resampling *cases* (not samples) keeps each case's samples together, so the interval
    reflects how much the result depends on which cases happen to be in the set.
    """
    d = np.asarray(deltas, dtype=float)
    if d.size == 0:
        raise ValueError("no paired cases to compare")
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, d.size, size=(n_boot, d.size))
    means = d[idx].mean(axis=1)
    lo, hi = np.quantile(means, [alpha / 2, 1 - alpha / 2])
    return float(d.mean()), float(lo), float(hi)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value. b = pass->fail flips, c = fail->pass flips."""
    if b < 0 or c < 0:
        raise ValueError("counts must be non-negative")
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a proportion; sensible even at 0/n and n/n."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return max(0.0, centre - half), min(1.0, centre + half)


def weighted_kappa(
    a: Sequence[int], b: Sequence[int], k: int = 5, weights: str = "quadratic"
) -> float:
    """Cohen's kappa for ordinal ratings 1..k. Quadratic weights punish big disagreements more."""
    if len(a) != len(b) or not a:
        raise ValueError("ratings must be non-empty and the same length")
    obs = np.zeros((k, k))
    for x, y in zip(a, b, strict=True):
        if not (1 <= x <= k and 1 <= y <= k):
            raise ValueError(f"ratings must be in 1..{k}")
        obs[x - 1, y - 1] += 1
    obs /= obs.sum()
    exp = np.outer(obs.sum(axis=1), obs.sum(axis=0))
    i, j = np.indices((k, k))
    if weights == "quadratic":
        w = ((i - j) ** 2) / (k - 1) ** 2
    elif weights == "linear":
        w = np.abs(i - j) / (k - 1)
    else:  # unweighted
        w = (i != j).astype(float)
    denom = (w * exp).sum()
    if denom == 0:
        return 1.0
    return float(1 - (w * obs).sum() / denom)


def _ranks(x: Sequence[float]) -> np.ndarray:
    arr = np.asarray(x, dtype=float)
    order = arr.argsort(kind="mergesort")
    ranks = np.empty(len(arr))
    ranks[order] = np.arange(1, len(arr) + 1)
    for value in np.unique(arr):  # average ranks for ties
        mask = arr == value
        ranks[mask] = ranks[mask].mean()
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b) or len(a) < 2:
        raise ValueError("need two equal-length sequences of at least 2 values")
    ra, rb = _ranks(a), _ranks(b)
    if ra.std() == 0 or rb.std() == 0:
        return 0.0
    return float(np.corrcoef(ra, rb)[0, 1])


def pass_hat_k(passes: Sequence[bool]) -> bool:
    """pass^k: the case only counts as reliable if every sample passed."""
    return bool(passes) and all(passes)


def majority(passes: Sequence[bool]) -> bool:
    return sum(passes) * 2 > len(passes)


def holm(p_values: dict[str, float], alpha: float = 0.05) -> set[str]:
    """Holm-Bonferroni: which hypotheses stay significant when many are tested at once.

    Testing a dozen groups at alpha=0.05 would flag one by chance about half the time; Holm keeps
    the chance of any false flag at alpha while losing little power.
    """
    ordered = sorted(p_values.items(), key=lambda kv: kv[1])
    m = len(ordered)
    rejected: set[str] = set()
    for i, (name, p) in enumerate(ordered):
        if p > alpha / (m - i):
            break
        rejected.add(name)
    return rejected

"""Paired bootstrap confidence intervals for differences in pass rate between two systems."""

from __future__ import annotations

import numpy as np


def rate(flags: list[bool] | np.ndarray) -> float:
    a = np.asarray(flags, dtype=float)
    return float(a.mean()) if a.size else float("nan")


def paired_bootstrap(
    a: list[bool], b: list[bool], n_boot: int = 4000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean of (b - a) over the same reports, with a 95% percentile interval."""
    x = np.asarray(a, dtype=float)
    y = np.asarray(b, dtype=float)
    if x.shape != y.shape or x.size == 0:
        raise ValueError("need two equal, non-empty samples")
    rng = np.random.default_rng(seed)
    diff = y - x
    idx = rng.integers(0, diff.size, size=(n_boot, diff.size))
    boots = diff[idx].mean(axis=1)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return float(diff.mean()), float(lo), float(hi)


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for a single proportion."""
    if n == 0:
        return (0.0, 1.0)
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return float(centre - half), float(centre + half)

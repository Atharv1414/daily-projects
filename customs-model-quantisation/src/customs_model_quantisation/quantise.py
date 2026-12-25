"""Turning a matrix of 32-bit numbers into 2 to 8-bit ones.

Weights are cut into groups along each row. A group stores one scale and one zero point, and each
weight becomes a small whole number: ``weight = scale * (level - zero)``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Array = np.ndarray
BITS = (2, 3, 4, 5, 6, 8)


@dataclass(frozen=True)
class Scheme:
    """How finely to cut. ``group`` of None means one scale for the whole matrix."""

    bits: int
    group: int | None = 32
    fit_range: bool = False

    def __post_init__(self) -> None:
        if self.bits not in BITS:
            raise ValueError(f"bits must be one of {BITS}")
        if self.group is not None and self.group < 1:
            raise ValueError("group must be at least 1")

    @property
    def levels(self) -> int:
        return 2**self.bits - 1


@dataclass(frozen=True)
class Levels:
    """Quantised weights before packing. ``scale`` and ``zero`` have one column per group."""

    q: Array
    scale: Array
    zero: Array
    scheme: Scheme

    def weights(self) -> Array:
        group = self.scheme.group or self.q.shape[1]
        columns = np.arange(self.q.shape[1]) // group
        scale = self.scale.astype(np.float32)[:, columns]
        return scale * (self.q.astype(np.float32) - self.zero.astype(np.float32)[:, columns])


def group_range(block: Array, scheme: Scheme) -> tuple[Array, Array]:
    """Scale and zero point for each row of a block. Zero is always exactly representable."""
    low = np.minimum(block.min(1), 0.0)
    high = np.maximum(block.max(1), 0.0)
    scale, zero = _scale(low, high, scheme.levels)
    if scheme.fit_range:
        # Cutting off the rare large weights can cost less than spreading few levels over them.
        best = _error(block, scale, zero, scheme.levels)
        for shrink in np.arange(0.95, 0.35, -0.05):
            s, z = _scale(low * shrink, high * shrink, scheme.levels)
            error = _error(block, s, z, scheme.levels)
            better = error < best
            scale, zero, best = (
                np.where(better, s, scale),
                np.where(better, z, zero),
                np.minimum(error, best),
            )
    return scale, zero


def _scale(low: Array, high: Array, levels: int) -> tuple[Array, Array]:
    # Rounded to 16 bits here, as stored, so that the levels are chosen for the value really used.
    scale = np.maximum((high - low) / levels, 1e-6).astype(np.float16).astype(np.float32)
    return scale, np.clip(np.round(-low / scale), 0, levels)


def to_levels(block: Array, scale: Array, zero: Array, levels: int) -> Array:
    return np.clip(np.round(block / scale[:, None] + zero[:, None]), 0, levels)


def _error(block: Array, scale: Array, zero: Array, levels: int) -> Array:
    back = (to_levels(block, scale, zero, levels) - zero[:, None]) * scale[:, None]
    return ((block - back) ** 2).sum(1)


def round_to_nearest(weight: Array, scheme: Scheme) -> Levels:
    """The simple way: look at each group by itself and round."""
    rows, columns = weight.shape
    if scheme.group is None:
        scale, zero = group_range(weight.reshape(1, -1), scheme)
        scale, zero = np.repeat(scale, rows)[:, None], np.repeat(zero, rows)[:, None]
        q = to_levels(weight, scale[:, 0], zero[:, 0], scheme.levels)
        return Levels(q.astype(np.uint8), scale, zero, scheme)
    q, scales, zeros = np.empty((rows, columns), np.uint8), [], []
    for start in range(0, columns, scheme.group):
        block = weight[:, start : start + scheme.group]
        scale, zero = group_range(block, scheme)
        q[:, start : start + scheme.group] = to_levels(block, scale, zero, scheme.levels)
        scales.append(scale)
        zeros.append(zero)
    return Levels(q, np.stack(scales, 1), np.stack(zeros, 1), scheme)


def gptq(weight: Array, gram: Array, scheme: Scheme, damping: float = 0.01) -> Levels:
    """GPTQ (Frantar et al., 2022): round one column at a time and let later columns make up for it.

    ``gram`` is the sum of ``x xT`` over real inputs to this matrix. It says which inputs move
    together, and so how an error in one weight can be cancelled by its neighbours. The aim is to
    keep the *output* close, not the weights.
    """
    if scheme.group is None:
        raise ValueError("GPTQ here works on groups")
    columns = weight.shape[1]
    if gram.shape != (columns, columns):
        raise ValueError("The statistics are for a different matrix")
    w = weight.astype(np.float64).copy()
    h = gram.astype(np.float64).copy()
    dead = np.diag(h) == 0
    h[dead, dead] = 1.0
    w[:, dead] = 0.0
    h[np.diag_indices(columns)] += damping * np.mean(np.diag(h))
    # Upper factor U of the inverse, with inverse = UT U. Row i says how an error in column i
    # is best shared among the columns after it, given that the ones before it can no longer move.
    upper = np.linalg.cholesky(np.linalg.inv(h)).T

    q, scales, zeros = np.empty(w.shape, np.uint8), [], []
    for start in range(0, columns, scheme.group):
        stop = min(start + scheme.group, columns)
        scale, zero = group_range(w[:, start:stop], scheme)
        scales.append(scale)
        zeros.append(zero)
        for i in range(start, stop):
            level = to_levels(w[:, i : i + 1], scale, zero, scheme.levels)[:, 0]
            q[:, i] = level
            error = (w[:, i] - (level - zero) * scale) / upper[i, i]
            w[:, i:] -= np.outer(error, upper[i, i:])
    return Levels(q, np.stack(scales, 1), np.stack(zeros, 1), scheme)

"""Scoring a model, and comparing two on the same lines."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .data import Line
from .model import Model
from .tariff import CODES
from .vocab import decode, prompts

Array = np.ndarray
CODE_LETTERS = 6


@dataclass(frozen=True)
class Answers:
    """What a model wrote for each line, and how sure it was of the whole answer."""

    texts: tuple[str, ...]
    confidence: Array

    def right(self, lines: list[Line]) -> Array:
        return np.array([t == x.answer for t, x in zip(self.texts, lines, strict=True)])


@dataclass(frozen=True)
class Score:
    exact: float
    code: float
    origin: float
    real_code: float
    """Share of answers whose code exists. The model writes letters, so it can invent one."""
    flips: float
    """Share of answers that differ from the full model's, right or wrong."""
    broken: float
    """Share of lines the full model got right and this one gets wrong."""
    gap: float
    """Expected calibration error: how far confidence is from the share that is right."""
    kept: float
    """Share of lines that can go through unchecked at the threshold set for the full model."""
    kept_wrong: float
    """Share of those that are wrong."""

    def as_dict(self) -> dict[str, float]:
        return {k: round(float(v), 5) for k, v in asdict(self).items()}


def ask(model: Model, lines: list[Line], batch: int = 256) -> Answers:
    texts: list[str] = []
    sure: list[Array] = []
    for start in range(0, len(lines), batch):
        letters, chances = model.answer(prompts([x.text for x in lines[start : start + batch]]))
        texts += decode(letters)
        sure.append(chances.astype(np.float64).prod(1))
    return Answers(tuple(texts), np.concatenate(sure) if sure else np.empty(0))


def calibration_gap(confidence: Array, right: Array, bins: int = 10) -> float:
    which = np.minimum((confidence * bins).astype(int), bins - 1)
    gap = 0.0
    for b in range(bins):
        inside = which == b
        if inside.any():
            gap += inside.mean() * abs(confidence[inside].mean() - right[inside].mean())
    return float(gap)


def threshold_for(answers: Answers, lines: list[Line], wrong_allowed: float) -> float:
    """Lowest confidence at which the answers above it are wrong no more often than allowed."""
    right = answers.right(lines)
    order = np.argsort(-answers.confidence)
    wrong_so_far = np.cumsum(~right[order]) / np.arange(1, len(lines) + 1)
    fine = np.flatnonzero(wrong_so_far <= wrong_allowed)
    return float(answers.confidence[order[fine[-1]]]) if fine.size else 1.0


def score(answers: Answers, lines: list[Line], full: Answers, threshold: float) -> Score:
    right, full_right = answers.right(lines), full.right(lines)
    known = set(CODES)
    kept = answers.confidence >= threshold
    return Score(
        exact=right.mean(),
        code=np.mean(
            [t[:CODE_LETTERS] == x.code for t, x in zip(answers.texts, lines, strict=True)]
        ),
        origin=np.mean(
            [t[CODE_LETTERS:] == x.origin for t, x in zip(answers.texts, lines, strict=True)]
        ),
        real_code=np.mean([t[:CODE_LETTERS] in known for t in answers.texts]),
        flips=np.mean([a != b for a, b in zip(answers.texts, full.texts, strict=True)]),
        broken=(full_right & ~right).mean(),
        gap=calibration_gap(answers.confidence, right),
        kept=kept.mean(),
        kept_wrong=(~right[kept]).mean() if kept.any() else 0.0,
    )


def difference(a: Array, b: Array, seed: int = 0, draws: int = 5000) -> tuple[float, float, float]:
    """Mean of ``a - b`` over the same lines, with a 95% bootstrap interval."""
    d = a.astype(float) - b.astype(float)
    rng = np.random.default_rng(seed)
    means = np.array([d[rng.integers(0, len(d), len(d))].mean() for _ in range(draws)])
    low, high = np.quantile(means, [0.025, 0.975])
    return float(d.mean()), float(low), float(high)

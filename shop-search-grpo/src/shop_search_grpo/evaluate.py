"""Scores on searches nobody trained on, with honest uncertainty."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .filters import Filter, FilterError, parse
from .rewards import Judge, f1, recall
from .searches import Search


@dataclass(frozen=True)
class Scores:
    """One number for each test search."""

    exact: np.ndarray  # 1 where exactly the right products came back
    f1: np.ndarray
    recall: np.ndarray
    shown: np.ndarray  # how many products came back
    valid: np.ndarray

    def summary(self, which: np.ndarray | None = None) -> dict[str, float]:
        pick = slice(None) if which is None else which
        return {
            "exact": float(self.exact[pick].mean()),
            "f1": float(self.f1[pick].mean()),
            "recall": float(self.recall[pick].mean()),
            "shown": float(np.median(self.shown[pick])),
            "valid": float(self.valid[pick].mean()),
        }


def score_filters(answers: list[Filter | None], tests: list[Search], judge: Judge) -> Scores:
    rows = []
    for answer, test in zip(answers, tests, strict=True):
        wanted = judge.results(test.meant)
        if answer is None:
            rows.append((0.0, 0.0, 0.0, 0, 0))
            continue
        got = judge.results(answer)
        same = float(np.array_equal(got, wanted))
        rows.append((same, f1(got, wanted), recall(got, wanted), int(got.sum()), 1))
    return Scores(*(np.array(column) for column in zip(*rows, strict=True)))


def read_programs(programs: list[list[str]]) -> list[Filter | None]:
    out: list[Filter | None] = []
    for program in programs:
        try:
            out.append(parse(program))
        except FilterError:
            out.append(None)
    return out


def by_group(scores: Scores, tests: list[Search]) -> dict[str, float]:
    """Exact results, split by how the search was worded and by what it asked for."""
    loose = np.array([t.loose for t in tests])
    parts = np.array([len(t.meant.clauses()) for t in tests])
    groups = {"everyday words only": ~loose, "some loose words": loose}
    groups |= {f"{n} parts": parts == n for n in range(2, 6)}
    for name in ("not_brand", "person", "max", "min", "waterproof", "light", "rated", "cheapest"):
        groups[f"with {name}"] = np.array([name in t.meant.clauses() for t in tests])
    return {name: float(scores.exact[g].mean()) for name, g in groups.items() if g.any()}


def paired_gap(
    a: list[np.ndarray], b: list[np.ndarray], seed: int = 0, draws: int = 4000
) -> tuple[float, float, float]:
    """How far ``a`` is ahead of ``b``, with a 95% interval.

    Each list holds one array per training seed. Training runs and test searches are both resampled,
    because either could have been lucky.
    """
    gap = np.stack(a) - np.stack(b)
    rng = np.random.default_rng(seed)
    runs, tests = gap.shape
    means = [
        gap[rng.integers(runs, size=runs)][:, rng.integers(tests, size=tests)].mean()
        for _ in range(draws)
    ]
    low, high = np.percentile(means, [2.5, 97.5])
    return float(gap.mean()), float(low), float(high)

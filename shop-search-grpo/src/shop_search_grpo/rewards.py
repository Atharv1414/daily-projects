"""How good a program is, judged only by what comes back from the shop."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache

import numpy as np

from .catalogue import Catalogue
from .filters import Filter, FilterError, parse, run

Reward = Callable[[np.ndarray, np.ndarray], float]


def f1(got: np.ndarray, wanted: np.ndarray) -> float:
    """1 when exactly the right products are shown, less for missing or extra ones."""
    shared = float((got & wanted).sum())
    total = float(got.sum() + wanted.sum())
    return 2 * shared / total if total else 0.0


def strict(got: np.ndarray, wanted: np.ndarray) -> float:
    """Half for overlap, half for being exactly right. The default.

    Overlap alone pays 0.9 for dropping a part of the search that hardly matters.
    """
    return 0.5 * f1(got, wanted) + 0.5 * float(np.array_equal(got, wanted))


def recall(got: np.ndarray, wanted: np.ndarray) -> float:
    """Were the right products in there somewhere? A tempting reward, and a bad one."""
    return float((got & wanted).sum()) / max(1.0, float(wanted.sum()))


class Judge:
    """Runs programs and remembers the answers, since the same ones come up thousands of times."""

    def __init__(self, shop: Catalogue, reward: Reward = f1) -> None:
        self.shop = shop
        self.reward = reward
        self._run = lru_cache(maxsize=50_000)(lambda query: run(query, shop))

    def results(self, query: Filter) -> np.ndarray:
        return self._run(query)

    def score(self, program: list[str], wanted: np.ndarray) -> float:
        try:
            query = parse(program)
        except FilterError:
            return 0.0
        return self.reward(self.results(query), wanted)


def outcomes(meant: list[Filter], judge: Judge, noise: float, seed: int) -> list[np.ndarray]:
    """What each shopper ended up happy with.

    Some shoppers leave with something they did not search for. For a share ``noise`` of searches
    the outcome therefore belongs to somebody else's search.
    """
    rng = np.random.default_rng(seed)
    right = [judge.results(m) for m in meant]
    swapped = rng.random(len(right)) < noise
    other = rng.integers(len(right), size=len(right))
    return [right[other[i]] if swapped[i] else right[i] for i in range(len(right))]

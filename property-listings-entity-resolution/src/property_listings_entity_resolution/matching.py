"""Fellegi-Sunter record linkage with parameters learned by expectation-maximisation.

For each field and agreement level the model holds m = P(level | same property) and
u = P(level | different properties). A pair's match weight is the sum of log2(m/u) over its
fields plus the prior log-odds, so each field's contribution is readable on its own ("postcode
agrees: +7.1 bits"). No labelled data is needed:

- u comes from random pairs, which are almost all non-matches;
- m and the prior come from EM over the blocked candidate pairs, with u held fixed. Holding u
  fixed is what keeps EM from drifting to a solution that just separates two kinds of non-match.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from .models import Comparison, Listing, MatchResult
from .similarity import FIELDS, LEVEL_COUNTS, MISSING, compare

log = logging.getLogger(__name__)
SMOOTH = 1e-3
# Blocked candidates are mostly non-matches; a prior above this means EM has drifted.
PRIOR_CAP = 0.5


@dataclass
class Model:
    m: list[np.ndarray]
    u: list[np.ndarray]
    prior: float
    iterations: int = 0

    def field_weights(self) -> list[np.ndarray]:
        return [np.log2(m / u) for m, u in zip(self.m, self.u, strict=True)]

    def to_rows(self) -> list[tuple[str, int, float, float]]:
        return [
            (name, level, float(self.m[f][level]), float(self.u[f][level]))
            for f, name in enumerate(FIELDS)
            for level in range(LEVEL_COUNTS[f])
        ]

    @classmethod
    def from_rows(cls, rows: Sequence[tuple[str, int, float, float]], prior: float) -> Model:
        m = [np.zeros(n) for n in LEVEL_COUNTS]
        u = [np.zeros(n) for n in LEVEL_COUNTS]
        index = {name: i for i, name in enumerate(FIELDS)}
        for name, level, mv, uv in rows:
            m[index[name]][level] = mv
            u[index[name]][level] = uv
        return cls(m, u, prior)


def vectors(comparisons: Sequence[Comparison]) -> np.ndarray:
    return np.array([c.levels for c in comparisons], dtype=np.int8).reshape(-1, len(FIELDS))


def _level_frequencies(matrix: np.ndarray, weights: np.ndarray | None = None) -> list[np.ndarray]:
    out = []
    w = np.ones(len(matrix)) if weights is None else weights
    for f, n in enumerate(LEVEL_COUNTS):
        col = matrix[:, f]
        counts = np.array([w[col == level].sum() for level in range(n)]) + SMOOTH
        out.append(counts / counts.sum())
    return out


def estimate_u(listings: Sequence[Listing], samples: int, seed: int) -> list[np.ndarray]:
    """u from random pairs *within the same town*.

    Every candidate pair already shares a town (or postcode), so u must describe non-matches in
    that same context. Sampling across the whole country instead makes "same town" look like
    strong evidence and pushes EM to call nearly every candidate a match.
    """
    rng = random.Random(seed)
    by_town: dict[str, list[Listing]] = {}
    for x in listings:
        by_town.setdefault(x.town, []).append(x)
    towns = [group for group in by_town.values() if len(group) > 1]
    if not towns:
        return _level_frequencies(vectors([]))
    weights = [len(g) for g in towns]
    local = _level_frequencies(
        vectors([compare(*rng.sample(rng.choices(towns, weights)[0], 2)) for _ in range(samples)])
    )
    # Town itself is the one field that must not be conditioned on town, or a near-miss on the
    # town name (which never happens within one town) would look like overwhelming evidence.
    country = _level_frequencies(
        vectors([compare(*rng.sample(listings, 2)) for _ in range(samples)])
    )
    local[FIELDS.index("town")] = country[FIELDS.index("town")]
    return local


def log_odds(model: Model, matrix: np.ndarray) -> np.ndarray:
    weights = model.field_weights()
    total = np.full(len(matrix), np.log2(model.prior / (1 - model.prior)))
    for f, w in enumerate(weights):
        col = matrix[:, f]
        present = col != MISSING
        total[present] += w[col[present]]
    return total


def fit(
    listings: Sequence[Listing], comparisons: Sequence[Comparison], iterations: int, seed: int = 11
) -> Model:
    matrix = vectors(comparisons)
    u = estimate_u(listings, samples=min(50_000, 20 * len(listings)), seed=seed)
    # EM finds a local optimum, so where it starts matters. Starting from "matches nearly always
    # agree fully" and a prior taken from pairs that agree exactly on postcode, number and street
    # keeps it from the degenerate answer where almost every candidate pair is called a match.
    m = []
    for n in LEVEL_COUNTS:
        start = np.full(n, 0.1 / max(1, n - 1))
        start[-1] = 0.9
        m.append(start / start.sum())
    exact = (
        (matrix[:, FIELDS.index("postcode")] == 2)
        & (matrix[:, FIELDS.index("street")] == 3)
        & (matrix[:, FIELDS.index("number")] == 1)
    )
    prior = float(np.clip(exact.mean() if len(matrix) else 0.1, 0.01, 0.5))
    model = Model(m, u, prior=prior)
    for i in range(iterations):
        odds = log_odds(model, matrix)
        p = 1 / (1 + np.exp2(-odds))
        new_prior = float(np.clip(p.mean(), 1e-4, PRIOR_CAP))
        new_m = _level_frequencies(matrix, p)
        change = max(float(np.abs(a - b).max()) for a, b in zip(new_m, model.m, strict=True))
        model = Model(new_m, u, new_prior, i + 1)
        if change < 1e-5:
            break
    log.info("EM converged after %d iterations, prior %.4f", model.iterations, model.prior)
    return model


def score(
    model: Model, comparisons: Sequence[Comparison], match_threshold: float, review_threshold: float
) -> list[MatchResult]:
    if not comparisons:
        return []
    odds = log_odds(model, vectors(comparisons))
    results = []
    for comparison, weight in zip(comparisons, odds, strict=True):
        w = float(weight)
        decision = (
            "match" if w >= match_threshold else "review" if w >= review_threshold else "non_match"
        )
        results.append(MatchResult(comparison.left, comparison.right, w, 1 / (1 + 2**-w), decision))
    return results


def explain(model: Model, comparison: Comparison) -> list[tuple[str, int, float]]:
    """Per-field contribution in bits, for the review queue and the README."""
    weights = model.field_weights()
    return [
        (FIELDS[f], level, 0.0 if level == MISSING else float(weights[f][level]))
        for f, level in enumerate(comparison.levels)
    ]

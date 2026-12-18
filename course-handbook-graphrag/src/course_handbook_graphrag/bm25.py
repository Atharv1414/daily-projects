"""Okapi BM25 over the handbook passages, written out with NumPy."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np

from .corpus import Passage
from .text import tokens


class BM25:
    def __init__(self, passages: list[Passage], k1: float = 1.4, b: float = 0.7) -> None:
        self.passages = passages
        self.k1 = k1
        self.b = b
        self.docs = [tokens(f"{p.heading} {p.text}") for p in passages]
        self.lengths = np.array([len(d) for d in self.docs], dtype=float)
        self.avg = float(self.lengths.mean()) if len(self.docs) else 0.0
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.postings: dict[str, list[tuple[int, int]]] = {}
        for i, d in enumerate(self.docs):
            for t, tf in Counter(d).items():
                self.postings.setdefault(t, []).append((i, tf))

    def scores(self, query: str) -> np.ndarray:
        out = np.zeros(len(self.docs))
        for t in set(tokens(query)):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, tf in self.postings[t]:
                norm = (
                    tf
                    * (self.k1 + 1)
                    / (tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg))
                )
                out[i] += idf * norm
        return out

    def search(
        self, query: str, k: int = 5, exclude: set[str] | None = None
    ) -> list[tuple[Passage, float]]:
        s = self.scores(query)
        order = np.argsort(-s, kind="stable")
        hits: list[tuple[Passage, float]] = []
        for i in order:
            if s[i] <= 0 or len(hits) >= k:
                break
            p = self.passages[int(i)]
            if exclude and p.pid in exclude:
                continue
            hits.append((p, float(s[i])))
        return hits

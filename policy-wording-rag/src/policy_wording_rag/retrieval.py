"""Sparse (BM25), dense (latent semantic analysis) and hybrid (reciprocal rank fusion) retrieval."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from .chunking import Chunk
from .text import tokens


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    rank: int


class BM25:
    """Okapi BM25 with the usual k1 and b. ``idf`` uses the +1 form so it is never negative."""

    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs = [Counter(tokens(c.text)) for c in chunks]
        self.lengths = np.array([sum(d.values()) for d in self.docs], dtype=float)
        self.avg = float(self.lengths.mean()) if len(chunks) else 0.0
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(chunks)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: str) -> np.ndarray:
        q = tokens(query)
        out = np.zeros(len(self.chunks))
        for i, d in enumerate(self.docs):
            norm = self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg)
            out[i] = sum(
                self.idf.get(t, 0.0) * d[t] * (self.k1 + 1) / (d[t] + norm) for t in q if t in d
            )
        return out


class LSA:
    """TF-IDF vectors projected onto the top singular vectors, so terms that co-occur ('burst',
    'pipe', 'leak',
    'water') land near each other even when a query and a clause share no exact word."""

    def __init__(self, chunks: list[Chunk], dims: int = 48) -> None:
        self.chunks = chunks
        docs = [tokens(c.text) for c in chunks]
        self.vocab = {t: i for i, t in enumerate(sorted({t for d in docs for t in d}))}
        tf = np.zeros((len(chunks), len(self.vocab)))
        for i, d in enumerate(docs):
            for t, k in Counter(d).items():
                tf[i, self.vocab[t]] = 1 + math.log(k)
        df = (tf > 0).sum(axis=0)
        self.idf = np.log((1 + len(chunks)) / (1 + df)) + 1
        x = tf * self.idf
        x /= np.linalg.norm(x, axis=1, keepdims=True) + 1e-12
        u, s, vt = np.linalg.svd(x, full_matrices=False)
        k = min(dims, len(s))
        self.components = vt[:k]
        self.doc_vectors = self._normalise(x @ self.components.T)

    @staticmethod
    def _normalise(m: np.ndarray) -> np.ndarray:
        return m / (np.linalg.norm(m, axis=-1, keepdims=True) + 1e-12)

    def embed(self, text: str) -> np.ndarray:
        v = np.zeros(len(self.vocab))
        for t, k in Counter(tokens(text)).items():
            if t in self.vocab:
                v[self.vocab[t]] = (1 + math.log(k)) * self.idf[self.vocab[t]]
        return self._normalise(v @ self.components.T)

    def scores(self, query: str) -> np.ndarray:
        return self.doc_vectors @ self.embed(query)


def rrf(rankings: Iterable[np.ndarray], k: int = 60) -> np.ndarray:
    """Reciprocal rank fusion: robust to the two scorers having different scales."""
    rankings = list(rankings)
    fused = np.zeros(len(rankings[0]))
    for scores in rankings:
        order = np.argsort(-scores, kind="stable")
        ranks = np.empty_like(order)
        ranks[order] = np.arange(1, len(order) + 1)
        fused += 1.0 / (k + ranks)
    return fused


class Retriever:
    """Searches a chunk set with BM25, LSA or both, optionally limited to one version of the
    wording."""

    def __init__(self, chunks: list[Chunk], mode: str = "hybrid") -> None:
        if mode not in {"bm25", "dense", "hybrid"}:
            raise ValueError(f"unknown mode {mode!r}")
        self.chunks = chunks
        self.mode = mode
        self.bm25 = BM25(chunks)
        self.lsa = LSA(chunks) if mode != "bm25" else None

    def search(self, query: str, k: int = 5, version: str | None = None) -> list[Hit]:
        if self.mode == "bm25":
            scores = self.bm25.scores(query)
        elif self.mode == "dense":
            scores = self.lsa.scores(query)
        else:
            scores = rrf([self.bm25.scores(query), self.lsa.scores(query)])
        allowed = np.array([version is None or c.version == version for c in self.chunks])
        scores = np.where(allowed, scores, -np.inf)
        order = [i for i in np.argsort(-scores, kind="stable") if np.isfinite(scores[i])][:k]
        return [Hit(self.chunks[i], float(scores[i]), r + 1) for r, i in enumerate(order)]

"""The non-LLM baseline: an interpolated n-gram model over the same BPE tokens.

Absolute discounting with interpolation (the core of Kneser-Ney, without continuation counts):
P(w | h) = max(c(h, w) - D, 0) / c(h) + D * N1+(h .) / c(h) * P(w | shorter h)
bottoming out in an add-one unigram, so every token has non-zero probability. It is also used as
a drafter for speculative decoding: guessing is cheap, and the target checks every guess.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np


class NGramModel:
    def __init__(self, vocab_size: int, order: int = 4, discount: float = 0.75):
        if order < 1:
            raise ValueError("order must be at least 1")
        if not 0 < discount < 1:
            raise ValueError("discount must be in (0, 1)")
        self.vocab_size = vocab_size
        self.order = order
        self.discount = discount
        self.counts: list[dict[tuple[int, ...], Counter[int]]] = [
            defaultdict(Counter) for _ in range(order)
        ]
        self.unigram = np.ones(vocab_size, np.float64)

    def fit(self, sequences: list[list[int]]) -> NGramModel:
        for seq in sequences:
            for i, tok in enumerate(seq):
                self.unigram[tok] += 1
                for n in range(1, self.order):
                    if i - n < 0:
                        break
                    self.counts[n][tuple(seq[i - n : i])][tok] += 1
        self.unigram /= self.unigram.sum()
        self._cache: dict[tuple[int, ...], np.ndarray] = {}
        return self

    def distribution(self, context: list[int]) -> np.ndarray:
        """P(next token | last order-1 tokens of context), a full vector over the vocabulary."""
        key = tuple(context[-(self.order - 1) :]) if self.order > 1 else ()
        if key in self._cache:
            return self._cache[key]
        p = self.unigram.copy()
        for n in range(1, self.order):
            if len(context) < n:
                break
            h = tuple(context[-n:])
            seen = self.counts[n].get(h)
            if not seen:
                break  # longer contexts were not seen either
            total = sum(seen.values())
            lower = p
            p = lower * (self.discount * len(seen) / total)
            for tok, c in seen.items():
                p[tok] += (c - self.discount) / total
        if len(self._cache) < 200_000:
            self._cache[key] = p
        return p

    def log_prob(self, seq: list[int]) -> float:
        return float(sum(np.log(self.distribution(seq[:i])[seq[i]]) for i in range(1, len(seq))))

    def greedy(self, context: list[int], k: int) -> list[int]:
        out, ctx = [], list(context)
        for _ in range(k):
            tok = int(np.argmax(self.distribution(ctx)))
            out.append(tok)
            ctx.append(tok)
        return out

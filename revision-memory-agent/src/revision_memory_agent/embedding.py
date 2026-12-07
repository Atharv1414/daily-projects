"""A small, dependency-free text embedding: hashed word, bigram and character-trigram features.

Good enough to find "the learner mixes up (a+b)^2" when asked about "expanding squared brackets",
runs in microseconds, and needs no model download. A real deployment would swap in a hosted
embedding model behind the same `embed` function.
"""

from __future__ import annotations

import hashlib
import re

import numpy as np

DIM = 2048
_WORD = re.compile(r"[a-z0-9]+")
_STOP = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "it",
        "its",
        "i",
        "me",
        "my",
        "we",
        "our",
        "you",
        "your",
        "they",
        "them",
        "he",
        "she",
        "his",
        "her",
        "this",
        "that",
        "with",
        "at",
        "by",
        "as",
        "from",
        "so",
        "do",
        "does",
        "did",
        "not",
        "but",
        "if",
        "then",
    }
)
# A handful of maths-revision synonyms so different phrasings land near each other.
_SYNONYMS = {
    "brackets": "bracket",
    "multiply": "expand",
    "squared": "square",
    "squaring": "square",
    "quadratics": "quadratic",
    "factorising": "factorise",
    "factorizing": "factorise",
    "factorize": "factorise",
    "examples": "example",
    "worked": "example",
    "exam": "exam",
    "test": "exam",
    "paper": "exam",
    "triangles": "triangle",
    "percentages": "percent",
    "percentage": "percent",
}


def _stem(word: str) -> str:
    word = _SYNONYMS.get(word, word)
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in _WORD.findall(text.lower()) if w not in _STOP]


def _bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    value = int.from_bytes(digest, "little")
    return value % DIM, 1.0 if (value >> 63) & 1 else -1.0


def embed(text: str) -> np.ndarray:
    vector = np.zeros(DIM, dtype=np.float32)
    words = tokens(text)
    features: list[tuple[str, float]] = [(f"w:{w}", 1.0) for w in words]
    features += [(f"b:{a}_{b}", 0.7) for a, b in zip(words, words[1:], strict=False)]
    for w in words:
        padded = f"#{w}#"
        features += [(f"c:{padded[i : i + 3]}", 0.25) for i in range(len(padded) - 2)]
    for feature, weight in features:
        index, sign = _bucket(feature)
        vector[index] += sign * weight
    norm = float(np.linalg.norm(vector))
    return vector / norm if norm else vector


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))

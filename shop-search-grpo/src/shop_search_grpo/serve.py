"""What runs in the shop: the trained model in plain NumPy, with a safety net.

No PyTorch is needed here. The weights are a file of under a megabyte.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .catalogue import Catalogue
from .filters import DIGITS, Filter, FilterError, parse, run
from .rules import rule_filter
from .tokens import END, GO, PAD, UNKNOWN, Vocabulary, split

WEIGHTS = Path(__file__).parent / "weights" / "model.npz"
LONGEST_PROGRAM = 13


def _softmax(x: np.ndarray) -> np.ndarray:
    x = np.exp(x - x.max(-1, keepdims=True))
    return x / x.sum(-1, keepdims=True)


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1 + np.tanh(np.sqrt(2 / np.pi) * (x + 0.044715 * x**3)))


class NumpyGPT:
    """The same network as ``network.TinyGPT``, one search at a time, keeping what it read."""

    def __init__(self, weights: dict[str, np.ndarray]) -> None:
        self.w = {k: v.astype(np.float32) for k, v in weights.items() if not k.startswith("shape.")}
        self.layers = int(weights["shape.layers"])
        self.heads = int(weights["shape.heads"])

    def _norm(self, x: np.ndarray, name: str) -> np.ndarray:
        centred = x - x.mean(-1, keepdims=True)
        scaled = centred / np.sqrt((centred**2).mean(-1, keepdims=True) + 1e-5)
        return scaled * self.w[f"{name}.weight"] + self.w[f"{name}.bias"]

    def _linear(self, x: np.ndarray, name: str) -> np.ndarray:
        return x @ self.w[f"{name}.weight"].T + self.w[f"{name}.bias"]

    def read(self, ids: list[int], past: list[dict[str, np.ndarray]]) -> np.ndarray:
        """Takes in more words and returns the scores for the next one."""
        start = past[0]["k"].shape[1] if past[0] else 0
        x = self.w["word.weight"][ids] + self.w["place.weight"][start : start + len(ids)]
        length = len(ids)
        for i in range(self.layers):
            name = f"blocks.{i}"
            mixed = self._linear(self._norm(x, f"{name}.norm1"), f"{name}.mix")
            q, k, v = (
                part.reshape(length, self.heads, -1).transpose(1, 0, 2)
                for part in np.split(mixed, 3, -1)
            )
            if past[i]:
                k = np.concatenate([past[i]["k"], k], 1)
                v = np.concatenate([past[i]["v"], v], 1)
            past[i].update(k=k, v=v)
            score = q @ k.transpose(0, 2, 1) / np.sqrt(k.shape[-1])
            late = np.triu(np.ones((length, k.shape[1]), dtype=bool), start + 1)
            score[:, late] = -np.inf
            seen = (_softmax(score) @ v).transpose(1, 0, 2).reshape(length, -1)
            x = x + self._linear(seen, f"{name}.out")
            up = _gelu(self._linear(self._norm(x, f"{name}.norm2"), f"{name}.up"))
            x = x + self._linear(up, f"{name}.down")
        return self._norm(x[-1], "norm") @ self.w["word.weight"].T


@dataclass(frozen=True)
class Answer:
    """What the shop shows: filters as removable chips, who chose them, and the products."""

    filter: Filter
    source: str  # "model", "phrase book" or "not understood"
    confidence: float
    products: np.ndarray
    unknown: tuple[str, ...] = ()  # words the model has never met

    @property
    def chips(self) -> list[str]:
        return [f"{n.replace('_', ' ')}: {getattr(self.filter, n)}" for n in self.filter.clauses()]


class SearchService:
    """Model first, inside limits it cannot break.

    * A price in the filter has to be a number the shopper typed.
    * If at least half of the words are new to the model, it does not guess.
    * If it writes nonsense, the phrase book answers. ``least_confidence`` can make that happen more
      often, but the study found no level at which it helps, so it is 0.
    """

    def __init__(
        self,
        model: NumpyGPT,
        words: Vocabulary,
        shop: Catalogue,
        least_confidence: float = 0.0,
        typed_numbers_only: bool = True,
    ) -> None:
        self.model = model
        self.words = words
        self.shop = shop
        self.least_confidence = least_confidence
        self.typed_numbers_only = typed_numbers_only
        self._digits = np.array([words.index[d] for d in DIGITS])
        self._never = [words.index[t] for t in (PAD, UNKNOWN, GO)]

    @classmethod
    def load(cls, shop: Catalogue, path: Path = WEIGHTS, **options) -> SearchService:
        with np.load(path, allow_pickle=False) as saved:
            arrays = {k: saved[k] for k in saved.files}
        names = [str(n) for n in arrays.pop("names")]
        words = Vocabulary(names)
        if words.names != names:
            raise ValueError("The saved vocabulary does not match this version of the filters.")
        return cls(NumpyGPT(arrays), words, shop, **options)

    def _limit_numbers(self, scores: np.ndarray, program: list[str], typed: set[str]) -> None:
        """While a price is being written, only digits that continue a typed number are possible."""
        start = len(program)
        while start and program[start - 1] in DIGITS:
            start -= 1
        if not start or program[start - 1] not in ("max", "min"):
            if not typed:
                scores[[self.words.index["max"], self.words.index["min"]]] = -np.inf
            return
        so_far = "".join(program[start:])
        fits = {n[len(so_far)] for n in typed if n.startswith(so_far) and len(n) > len(so_far)}
        scores[[self.words.index[d] for d in DIGITS if d not in fits]] = -np.inf
        if so_far not in typed:  # not finished, so nothing but a digit may follow
            others = np.ones(len(scores), dtype=bool)
            others[self._digits] = False
            scores[others] = -np.inf

    def write(self, text: str) -> tuple[list[str], float]:
        """The likeliest program, and how likely the model thought it was as a whole."""
        past: list[dict[str, np.ndarray]] = [{} for _ in range(self.model.layers)]
        typed = {n for n in re.findall(r"(?<!\S)[1-9]\d{0,3}(?!\S)", text.replace("£", " "))}
        ids, program, sure = self.words.prompt(text), [], 1.0
        for _ in range(LONGEST_PROGRAM):
            scores = self.model.read(ids, past)
            scores[self._never] = -np.inf
            if self.typed_numbers_only:
                self._limit_numbers(scores, program, typed)
            chances = _softmax(scores)
            best = int(chances.argmax())
            sure *= float(chances[best])
            if self.words.names[best] == END:
                return program, sure
            program.append(self.words.names[best])
            ids = [best]
        return program, 0.0  # it never finished

    def search(self, text: str) -> Answer:
        if not text.strip():
            raise ValueError("Type something to search for.")
        typed = split(text)
        unknown = tuple(w for w in typed if w not in self.words.index)
        if typed and 2 * len(unknown) >= len(typed):
            query = rule_filter(text)
            found = np.flatnonzero(run(query, self.shop)) if query.clauses() else np.array([], int)
            return Answer(query, "not understood", 0.0, found, unknown)
        program, sure = self.write(text)
        source = "model"
        try:
            query = parse(program)
        except FilterError:
            sure, query = -1.0, Filter()
        if sure < self.least_confidence:
            source, query, sure = "phrase book", rule_filter(text), max(sure, 0.0)
        return Answer(query, source, sure, np.flatnonzero(run(query, self.shop)), unknown)

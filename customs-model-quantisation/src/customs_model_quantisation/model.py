"""A small GPT that runs on NumPy alone, with any mix of plain and packed weight matrices."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Protocol

import numpy as np

from .vocab import ANSWER_LENGTH, LETTERS, SEQUENCE_LENGTH

Array = np.ndarray
Observer = Callable[[str, Array], None]
KINDS = ("qkv", "proj", "fc1", "fc2")


@dataclass(frozen=True)
class Config:
    layers: int = 3
    width: int = 128
    heads: int = 4
    vocab: int = len(LETTERS)
    length: int = SEQUENCE_LENGTH

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


class Linear(Protocol):
    """Anything that can stand in for a weight matrix."""

    def __call__(self, x: Array) -> Array: ...

    @property
    def nbytes(self) -> int: ...


@dataclass(frozen=True)
class Dense:
    """An ordinary matrix, stored as rows of outputs by columns of inputs."""

    weight: Array

    def __call__(self, x: Array) -> Array:
        return x @ self.weight.T

    @property
    def nbytes(self) -> int:
        return self.weight.size * 4


def layer_names(config: Config) -> list[str]:
    return [f"b{i}.{kind}" for i in range(config.layers) for kind in KINDS]


def _norm(x: Array, gain: Array, bias: Array) -> Array:
    centred = x - x.mean(-1, keepdims=True)
    return centred / np.sqrt((centred**2).mean(-1, keepdims=True) + 1e-5) * gain + bias


def _gelu(x: Array) -> Array:
    return 0.5 * x * (1 + np.tanh(0.7978845608 * (x + 0.044715 * x**3)))


def softmax(x: Array) -> Array:
    x = x - x.max(-1, keepdims=True)
    e = np.exp(x)
    return e / e.sum(-1, keepdims=True)


class Model:
    """``small`` holds embeddings and norms, which stay as floats. ``linears`` holds the rest."""

    def __init__(self, config: Config, small: dict[str, Array], linears: dict[str, Linear]) -> None:
        missing = set(layer_names(config)) - set(linears)
        if missing:
            raise ValueError(f"Missing weight matrices: {sorted(missing)}")
        self.config = config
        self.small = small
        self.linears = linears

    @classmethod
    def from_weights(cls, config: Config, weights: dict[str, Array]) -> Model:
        names = set(layer_names(config))
        weights = {k: np.asarray(v, dtype=np.float32) for k, v in weights.items()}
        return cls(
            config,
            {k: v for k, v in weights.items() if k not in names},
            {k: Dense(weights[k]) for k in layer_names(config)},
        )

    def swap(self, **linears: Linear) -> Model:
        """A copy with some matrices replaced. Names use ``__`` for the dot."""
        return self.with_linears({k.replace("__", "."): v for k, v in linears.items()})

    def with_linears(self, linears: dict[str, Linear]) -> Model:
        return Model(self.config, self.small, {**self.linears, **linears})

    def weight(self, name: str) -> Array:
        layer = self.linears[name]
        if not isinstance(layer, Dense):
            raise TypeError(f"{name} is already packed")
        return layer.weight

    @property
    def linear_bytes(self) -> int:
        return sum(layer.nbytes for layer in self.linears.values())

    @property
    def nbytes(self) -> int:
        """Size of everything, with the small parts counted as 16-bit once any matrix is packed."""
        packed = any(not isinstance(x, Dense) for x in self.linears.values())
        return self.linear_bytes + sum(v.size for v in self.small.values()) * (2 if packed else 4)

    def forward(
        self,
        tokens: Array,
        cache: list[tuple[Array, Array]] | None = None,
        observe: Observer | None = None,
    ) -> tuple[Array, list[tuple[Array, Array]]]:
        """Logits for every position given, and the keys and values needed to carry on from here."""
        cfg = self.config
        past = cache[0][0].shape[2] if cache else 0
        batch, steps = tokens.shape
        if past + steps > cfg.length:
            raise ValueError(f"The model reads {cfg.length} letters at most")
        x = self.small["tok"][tokens] + self.small["pos"][past : past + steps]
        mask = np.triu(np.full((steps, past + steps), -1e9, dtype=np.float32), k=past + 1)
        grown: list[tuple[Array, Array]] = []

        def run(name: str, value: Array) -> Array:
            if observe is not None:
                observe(name, value)
            return self.linears[name](value)

        for i in range(cfg.layers):
            h = _norm(x, self.small[f"b{i}.ln1.g"], self.small[f"b{i}.ln1.b"])
            qkv = run(f"b{i}.qkv", h).reshape(batch, steps, 3, cfg.heads, -1)
            q, k, v = qkv.transpose(2, 0, 3, 1, 4)
            if cache:
                k = np.concatenate([cache[i][0], k], axis=2)
                v = np.concatenate([cache[i][1], v], axis=2)
            grown.append((k, v))
            scores = q @ k.transpose(0, 1, 3, 2) / np.sqrt(np.float32(q.shape[-1])) + mask
            mixed = (softmax(scores) @ v).transpose(0, 2, 1, 3).reshape(batch, steps, cfg.width)
            x = x + run(f"b{i}.proj", mixed)
            h = _norm(x, self.small[f"b{i}.ln2.g"], self.small[f"b{i}.ln2.b"])
            x = x + run(f"b{i}.fc2", _gelu(run(f"b{i}.fc1", h)))
        x = _norm(x, self.small["lnf.g"], self.small["lnf.b"])
        return x @ self.small["tok"].T, grown

    def answer(self, prompts: Array) -> tuple[Array, Array]:
        """The most likely answer, letter by letter, and the probability of each letter chosen."""
        logits, cache = self.forward(prompts)
        letters, chances = [], []
        for step in range(ANSWER_LENGTH):
            p = softmax(logits[:, -1])
            best = p.argmax(-1)
            letters.append(best)
            chances.append(np.take_along_axis(p, best[:, None], 1)[:, 0])
            if step < ANSWER_LENGTH - 1:
                logits, cache = self.forward(best[:, None], cache)
        return np.stack(letters, 1), np.stack(chances, 1)

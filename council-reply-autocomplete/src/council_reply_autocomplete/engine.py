"""A NumPy inference engine for the tiny GPT, with a key-value cache that can be rolled back.

Training happens in PyTorch (see train.py); serving happens here, with no PyTorch needed. That
mirrors how real LLM serving stacks are built and makes the cost of each forward pass explicit.
Rollback matters for speculative decoding: when the target rejects a drafted token, the cache
entries written for the rejected tokens must be discarded.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import ModelConfig

Weights = dict[str, np.ndarray]


class ContextOverflow(ValueError):
    """The sequence would not fit in the model's context window."""


@dataclass
class KVCache:
    keys: list[np.ndarray]
    values: list[np.ndarray]
    length: int = 0

    def truncate(self, length: int) -> None:
        if not 0 <= length <= self.length:
            raise ValueError(f"cannot truncate cache of length {self.length} to {length}")
        self.length = length  # stale entries beyond `length` are simply overwritten later


@dataclass
class CallCounter:
    calls: int = 0
    tokens: int = 0
    history: list[int] = field(default_factory=list)

    def record(self, n: int) -> None:
        self.calls += 1
        self.tokens += n
        self.history.append(n)


def _layer_norm(x: np.ndarray, g: np.ndarray, b: np.ndarray) -> np.ndarray:
    mu = x.mean(-1, keepdims=True)
    var = ((x - mu) ** 2).mean(-1, keepdims=True)
    return (x - mu) / np.sqrt(var + 1e-5) * g + b


def _gelu(x: np.ndarray) -> np.ndarray:
    return 0.5 * x * (1.0 + np.tanh(0.7978845608028654 * (x + 0.044715 * x**3)))


def softmax(x: np.ndarray, axis: int = -1) -> np.ndarray:
    z = x - x.max(axis=axis, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=axis, keepdims=True)


class TinyGPT:
    """Pre-norm decoder-only transformer, learned positions, tied embeddings."""

    def __init__(self, cfg: ModelConfig, weights: Weights):
        self.cfg = cfg
        self.w = {k: np.asarray(v, dtype=np.float32) for k, v in weights.items()}
        expected = set(weight_names(cfg))
        if set(self.w) != expected:
            missing, extra = expected - set(self.w), set(self.w) - expected
            raise ValueError(
                f"weights do not match config: missing {sorted(missing)[:3]}, extra {sorted(extra)[:3]}"
            )
        self.counter = CallCounter()

    @classmethod
    def random(cls, cfg: ModelConfig, seed: int = 0, scale: float = 0.08) -> TinyGPT:
        rng = np.random.default_rng(seed)
        w: Weights = {}
        for name, shape in weight_shapes(cfg).items():
            if name.endswith("_g"):
                w[name] = np.ones(shape, np.float32)
            elif name.endswith("_b"):
                w[name] = np.zeros(shape, np.float32)
            else:
                w[name] = (rng.standard_normal(shape) * scale).astype(np.float32)
        return cls(cfg, w)

    @classmethod
    def load(cls, path: Path) -> TinyGPT:
        data = np.load(path)
        cfg = ModelConfig(**{k: int(data[f"cfg.{k}"]) for k in ModelConfig().to_dict()})
        return cls(cfg, {k: data[k] for k in data.files if not k.startswith("cfg.")})

    def save(self, path: Path) -> None:
        extra = {f"cfg.{k}": np.array(v) for k, v in self.cfg.to_dict().items()}
        np.savez_compressed(path, **self.w, **extra)

    def new_cache(self) -> KVCache:
        c, h = self.cfg, self.cfg.n_head
        shape = (h, c.context, c.head_dim)
        return KVCache(
            [np.zeros(shape, np.float32) for _ in range(c.n_layer)],
            [np.zeros(shape, np.float32) for _ in range(c.n_layer)],
        )

    def forward(self, tokens: list[int] | np.ndarray, cache: KVCache) -> np.ndarray:
        """Appends `tokens` after what the cache holds; returns logits for each new position.

        One call with k tokens costs about the same as one call with 1 token at this size, because
        the weights are read once either way. Speculative decoding is built on exactly that.
        """
        ids = np.asarray(tokens, dtype=np.int64)
        n, start, c = len(ids), cache.length, self.cfg
        if n == 0:
            raise ValueError("forward needs at least one token")
        if start + n > c.context:
            raise ContextOverflow(f"{start + n} tokens exceed the context of {c.context}")
        self.counter.record(n)
        w = self.w
        x = w["tok_emb"][ids] + w["pos_emb"][start : start + n]
        hd, nh = c.head_dim, c.n_head
        # Causal mask over [cached + new] keys for the new queries.
        total = start + n
        mask = np.triu(np.full((n, total), -np.inf, np.float32), k=start + 1)
        for layer in range(c.n_layer):
            p = f"h{layer}."
            h = _layer_norm(x, w[p + "ln1_g"], w[p + "ln1_b"])
            qkv = h @ w[p + "qkv_w"] + w[p + "qkv_b"]
            q, k, v = np.split(qkv, 3, axis=-1)
            q = q.reshape(n, nh, hd).transpose(1, 0, 2)
            cache.keys[layer][:, start:total] = k.reshape(n, nh, hd).transpose(1, 0, 2)
            cache.values[layer][:, start:total] = v.reshape(n, nh, hd).transpose(1, 0, 2)
            keys = cache.keys[layer][:, :total]
            vals = cache.values[layer][:, :total]
            att = softmax(q @ keys.transpose(0, 2, 1) / np.sqrt(hd) + mask)
            y = (att @ vals).transpose(1, 0, 2).reshape(n, c.d_model)
            x = x + y @ w[p + "proj_w"] + w[p + "proj_b"]
            h = _layer_norm(x, w[p + "ln2_g"], w[p + "ln2_b"])
            x = x + _gelu(h @ w[p + "fc_w"] + w[p + "fc_b"]) @ w[p + "out_w"] + w[p + "out_b"]
        cache.length = total
        x = _layer_norm(x, w["lnf_g"], w["lnf_b"])
        return x @ w["tok_emb"].T

    def logits_full(self, tokens: list[int]) -> np.ndarray:
        """No cache: recomputes the whole prefix. Used to check the cache and as a slow baseline."""
        return self.forward(tokens, self.new_cache())

    def nbytes(self) -> int:
        return sum(v.nbytes for v in self.w.values())


def weight_shapes(cfg: ModelConfig) -> dict[str, tuple[int, ...]]:
    d = cfg.d_model
    shapes: dict[str, tuple[int, ...]] = {
        "tok_emb": (cfg.vocab_size, d),
        "pos_emb": (cfg.context, d),
    }
    for i in range(cfg.n_layer):
        p = f"h{i}."
        shapes.update(
            {
                p + "ln1_g": (d,),
                p + "ln1_b": (d,),
                p + "qkv_w": (d, 3 * d),
                p + "qkv_b": (3 * d,),
                p + "proj_w": (d, d),
                p + "proj_b": (d,),
                p + "ln2_g": (d,),
                p + "ln2_b": (d,),
                p + "fc_w": (d, 4 * d),
                p + "fc_b": (4 * d,),
                p + "out_w": (4 * d, d),
                p + "out_b": (d,),
            }
        )
    shapes.update({"lnf_g": (d,), "lnf_b": (d,)})
    return shapes


def weight_names(cfg: ModelConfig) -> list[str]:
    return list(weight_shapes(cfg))

"""Model sizes and run settings. Everything is small enough to train on a laptop CPU in minutes."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int = 512
    context: int = 256
    d_model: int = 256
    n_layer: int = 4
    n_head: int = 4

    def __post_init__(self) -> None:
        if self.d_model % self.n_head:
            raise ValueError("d_model must divide evenly between heads")
        if min(self.vocab_size, self.context, self.d_model, self.n_layer, self.n_head) < 1:
            raise ValueError("all sizes must be positive")

    @property
    def head_dim(self) -> int:
        return self.d_model // self.n_head

    def parameter_count(self) -> int:
        d, v, t, n = self.d_model, self.vocab_size, self.context, self.n_layer
        per_layer = (
            4 * d + (d * 3 * d + 3 * d) + (d * d + d) + (d * 4 * d + 4 * d) + (4 * d * d + d)
        )
        return v * d + t * d + n * per_layer + 2 * d

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


# The model we want answers from, and a model about a fiftieth of its size to guess ahead.
TARGET = ModelConfig(d_model=192, n_layer=4, n_head=4)
DRAFT = ModelConfig(d_model=64, n_layer=1, n_head=2)


@dataclass(frozen=True)
class TrainSettings:
    steps: int = 1500
    batch_size: int = 24
    lr: float = 3e-3
    warmup: int = 100
    weight_decay: float = 0.05
    seed: int = 1234


def artifacts_dir() -> Path:
    """Trained weights live outside git; override with REPLY_ARTIFACTS."""
    return Path(os.environ.get("REPLY_ARTIFACTS", "artifacts"))

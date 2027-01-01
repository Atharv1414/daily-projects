"""A small GPT in PyTorch. About a quarter of a million parameters, trained from nothing."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from .tokens import MAX_LENGTH


@dataclass(frozen=True)
class Shape:
    vocabulary: int
    width: int = 96
    layers: int = 2
    heads: int = 4


class Block(nn.Module):
    def __init__(self, shape: Shape) -> None:
        super().__init__()
        self.heads = shape.heads
        self.norm1, self.norm2 = nn.LayerNorm(shape.width), nn.LayerNorm(shape.width)
        self.mix = nn.Linear(shape.width, 3 * shape.width)
        self.out = nn.Linear(shape.width, shape.width)
        self.up = nn.Linear(shape.width, 4 * shape.width)
        self.down = nn.Linear(4 * shape.width, shape.width)

    def forward(
        self, x: torch.Tensor, mask: torch.Tensor, past: dict | None = None
    ) -> torch.Tensor:
        batch, length, width = x.shape
        q, k, v = (
            part.view(batch, length, self.heads, -1).transpose(1, 2)
            for part in self.mix(self.norm1(x)).chunk(3, dim=-1)
        )
        if past is not None:
            if "k" in past:
                k, v = torch.cat([past["k"], k], 2), torch.cat([past["v"], v], 2)
            past["k"], past["v"] = k, v
        seen = F.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        x = x + self.out(seen.transpose(1, 2).reshape(batch, length, width))
        return x + self.down(F.gelu(self.up(self.norm2(x)), approximate="tanh"))


class TinyGPT(nn.Module):
    """Prompts are padded on the left, so every program starts in the same column."""

    def __init__(self, shape: Shape) -> None:
        super().__init__()
        self.shape = shape
        self.word = nn.Embedding(shape.vocabulary, shape.width)
        self.place = nn.Embedding(MAX_LENGTH, shape.width)
        self.blocks = nn.ModuleList(Block(shape) for _ in range(shape.layers))
        self.norm = nn.LayerNorm(shape.width)
        for name, p in self.named_parameters():
            if p.dim() > 1:
                nn.init.normal_(p, std=0.02)
            elif name.endswith("bias"):
                nn.init.zeros_(p)

    def forward(self, ids: torch.Tensor, past: list[dict] | None = None) -> torch.Tensor:
        """Scores for the next word at every place.

        ``past`` is one empty dict for each block. It fills with what has been read so far, and then
        only the newest word of ``ids`` is worked on.
        """
        real = ids != 0
        places = (real.cumsum(1) - 1).clamp(min=0)
        length = ids.shape[1]
        if past is not None and "k" in past[0]:
            mask = real[:, None, None, :]
            ids, places = ids[:, -1:], places[:, -1:]
        else:
            causal = torch.ones(length, length, dtype=torch.bool).tril()
            mask = causal & real[:, None, None, :]
            mask = mask | torch.eye(length, dtype=torch.bool)  # so that padding never sees nothing
        x = self.word(ids) + self.place(places)
        for i, block in enumerate(self.blocks):
            x = block(x, mask, None if past is None else past[i])
        return self.norm(x) @ self.word.weight.T

    def to_arrays(self) -> dict[str, np.ndarray]:
        arrays = {k: v.detach().numpy().astype(np.float16) for k, v in self.state_dict().items()}
        return arrays | {f"shape.{k}": np.array(v) for k, v in asdict(self.shape).items()}

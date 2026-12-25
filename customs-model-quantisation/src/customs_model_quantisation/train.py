"""Training the 32-bit model with PyTorch. Needed once; everything after it is NumPy."""

from __future__ import annotations

import math
import time
from collections.abc import Callable

import numpy as np

from .data import training_lines
from .model import Config, Model
from .vocab import PROMPT_LENGTH, sequences


def train(
    config: Config,
    steps: int = 2600,
    batch: int = 96,
    lines: int = 60_000,
    seed: int = 1,
    log: Callable[[str], None] = print,
) -> Model:
    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.manual_seed(seed)

    class Block(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            d = config.width
            self.ln1, self.ln2 = nn.LayerNorm(d), nn.LayerNorm(d)
            self.qkv, self.proj = nn.Linear(d, 3 * d, bias=False), nn.Linear(d, d, bias=False)
            self.fc1, self.fc2 = nn.Linear(d, 4 * d, bias=False), nn.Linear(4 * d, d, bias=False)

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            b, t, d = x.shape
            q, k, v = self.qkv(self.ln1(x)).view(b, t, 3, config.heads, -1).permute(2, 0, 3, 1, 4)
            y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            x = x + self.proj(y.transpose(1, 2).reshape(b, t, d))
            return x + self.fc2(F.gelu(self.fc1(self.ln2(x)), approximate="tanh"))

    class Net(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.tok = nn.Parameter(torch.randn(config.vocab, config.width) * 0.02)
            self.pos = nn.Parameter(torch.randn(config.length, config.width) * 0.02)
            self.blocks = nn.ModuleList(Block() for _ in range(config.layers))
            self.lnf = nn.LayerNorm(config.width)

        def forward(self, tokens: torch.Tensor) -> torch.Tensor:
            x = self.tok[tokens] + self.pos[: tokens.shape[1]]
            for block in self.blocks:
                x = block(x)
            return self.lnf(x[:, PROMPT_LENGTH - 1 :]) @ self.tok.T

    net = Net()
    for name, p in net.named_parameters():
        if name.endswith(("proj.weight", "fc2.weight")):
            nn.init.normal_(p, std=0.02 / math.sqrt(2 * config.layers))
        elif name.endswith("weight") and p.dim() == 2:
            nn.init.normal_(p, std=0.02)
    data = torch.from_numpy(sequences(training_lines(lines, seed)))
    decay = [p for p in net.parameters() if p.dim() == 2]
    rest = [p for p in net.parameters() if p.dim() < 2]
    optimiser = torch.optim.AdamW(
        [{"params": decay, "weight_decay": 0.05}, {"params": rest, "weight_decay": 0.0}],
        lr=1e-3,
        betas=(0.9, 0.98),
    )
    peak, warm = 2e-3, max(1, steps // 16)
    order = torch.Generator().manual_seed(seed)
    began = time.perf_counter()
    for step in range(steps):
        share = (
            step / warm
            if step < warm
            else 0.5 * (1 + math.cos(math.pi * (step - warm) / (steps - warm)))
        )
        for g in optimiser.param_groups:
            g["lr"] = peak * max(share, 0.02)
        part = data[torch.randint(len(data), (batch,), generator=order)]
        loss = F.cross_entropy(net(part[:, :-1]).flatten(0, 1), part[:, PROMPT_LENGTH:].flatten())
        optimiser.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        optimiser.step()
        if step % 100 == 0 or step == steps - 1:
            log(f"step {step:5d}  loss {loss.item():.4f}  {time.perf_counter() - began:5.0f}s")
    return Model.from_weights(config, _export(net, config))


def _export(net: object, config: Config) -> dict[str, np.ndarray]:
    names = {"tok": "tok", "pos": "pos", "lnf.weight": "lnf.g", "lnf.bias": "lnf.b"}
    for i in range(config.layers):
        for kind in ("qkv", "proj", "fc1", "fc2"):
            names[f"blocks.{i}.{kind}.weight"] = f"b{i}.{kind}"
        for norm in ("ln1", "ln2"):
            names[f"blocks.{i}.{norm}.weight"] = f"b{i}.{norm}.g"
            names[f"blocks.{i}.{norm}.bias"] = f"b{i}.{norm}.b"
    return {names[k]: v.detach().numpy() for k, v in net.named_parameters()}  # type: ignore[attr-defined]

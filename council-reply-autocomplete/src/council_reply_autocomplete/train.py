"""Training the target and draft models from scratch with PyTorch, then exporting to NumPy.

PyTorch is an optional extra (`pip install -e ".[train]"`). The exported `.npz` files are what the
NumPy engine serves, so everything after training runs without it. The PyTorch module mirrors the
engine's weight names exactly, and a test checks both produce the same logits.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import ModelConfig, TrainSettings
from .engine import TinyGPT, weight_names


@dataclass
class TrainResult:
    model: TinyGPT
    train_loss: list[float]
    val_loss: list[tuple[int, float]]
    seconds: float


def build_torch_model(
    cfg: ModelConfig,
):  # pragma: no cover - exercised only when torch is installed
    import torch
    from torch import nn
    from torch.nn import functional as F

    class Block(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            d = cfg.d_model
            self.ln1 = nn.LayerNorm(d)
            self.qkv = nn.Linear(d, 3 * d)
            self.proj = nn.Linear(d, d)
            self.ln2 = nn.LayerNorm(d)
            self.fc = nn.Linear(d, 4 * d)
            self.out = nn.Linear(4 * d, d)

        def forward(self, x):
            b, t, d = x.shape
            q, k, v = self.qkv(self.ln1(x)).split(d, dim=2)
            shape = (b, t, cfg.n_head, cfg.head_dim)
            q, k, v = (z.view(shape).transpose(1, 2) for z in (q, k, v))
            y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
            x = x + self.proj(y.transpose(1, 2).reshape(b, t, d))
            return x + self.out(F.gelu(self.fc(self.ln2(x)), approximate="tanh"))

    class GPT(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.tok = nn.Embedding(cfg.vocab_size, cfg.d_model)
            self.pos = nn.Embedding(cfg.context, cfg.d_model)
            self.blocks = nn.ModuleList(Block() for _ in range(cfg.n_layer))
            self.lnf = nn.LayerNorm(cfg.d_model)
            for p in self.parameters():
                if p.dim() > 1:
                    nn.init.normal_(p, 0.0, 0.02)

        def forward(self, idx):
            x = self.tok(idx) + self.pos(torch.arange(idx.shape[1], device=idx.device))
            for blk in self.blocks:
                x = blk(x)
            return self.lnf(x) @ self.tok.weight.T

    return GPT()


def export(module, cfg: ModelConfig) -> TinyGPT:  # pragma: no cover - needs torch
    """Copies PyTorch weights into the engine's layout (Linear weights are transposed)."""
    sd = {k: v.detach().cpu().numpy() for k, v in module.state_dict().items()}
    w = {
        "tok_emb": sd["tok.weight"],
        "pos_emb": sd["pos.weight"],
        "lnf_g": sd["lnf.weight"],
        "lnf_b": sd["lnf.bias"],
    }
    for i in range(cfg.n_layer):
        b, p = f"blocks.{i}.", f"h{i}."
        w[p + "ln1_g"], w[p + "ln1_b"] = sd[b + "ln1.weight"], sd[b + "ln1.bias"]
        w[p + "ln2_g"], w[p + "ln2_b"] = sd[b + "ln2.weight"], sd[b + "ln2.bias"]
        for ours, theirs in (("qkv", "qkv"), ("proj", "proj"), ("fc", "fc"), ("out", "out")):
            w[p + ours + "_w"] = sd[b + theirs + ".weight"].T.copy()
            w[p + ours + "_b"] = sd[b + theirs + ".bias"]
    assert set(w) == set(weight_names(cfg))
    return TinyGPT(cfg, w)


def train(
    cfg: ModelConfig,
    train_ids: np.ndarray,
    val_ids: np.ndarray,
    settings: TrainSettings,
    label: str = "model",
    log=print,
) -> TrainResult:  # pragma: no cover - needs torch
    """AdamW with warm-up and cosine decay on random windows of the concatenated corpus."""
    import torch
    from torch.nn import functional as F

    torch.manual_seed(settings.seed)
    rng = np.random.default_rng(settings.seed)
    model = build_torch_model(cfg)
    decay = [p for p in model.parameters() if p.dim() > 1]
    no_decay = [p for p in model.parameters() if p.dim() <= 1]
    opt = torch.optim.AdamW(
        [
            {"params": decay, "weight_decay": settings.weight_decay},
            {"params": no_decay, "weight_decay": 0.0},
        ],
        lr=settings.lr,
        betas=(0.9, 0.95),
    )
    t = cfg.context

    def batch(ids: np.ndarray, n: int) -> tuple:
        starts = rng.integers(0, len(ids) - t - 1, size=n)
        x = np.stack([ids[s : s + t] for s in starts])
        y = np.stack([ids[s + 1 : s + t + 1] for s in starts])
        return torch.from_numpy(x), torch.from_numpy(y)

    @torch.no_grad()
    def evaluate() -> float:
        model.eval()
        g = np.random.default_rng(0)
        starts = g.integers(0, len(val_ids) - t - 1, size=32)
        x = torch.from_numpy(np.stack([val_ids[s : s + t] for s in starts]))
        y = torch.from_numpy(np.stack([val_ids[s + 1 : s + t + 1] for s in starts]))
        loss = F.cross_entropy(model(x).reshape(-1, cfg.vocab_size), y.reshape(-1)).item()
        model.train()
        return loss

    losses, vals = [], []
    t0 = time.perf_counter()
    for step in range(settings.steps):
        lr = (
            settings.lr
            * min(1.0, (step + 1) / settings.warmup)
            * 0.5
            * (1 + math.cos(math.pi * step / settings.steps))
        )
        for g in opt.param_groups:
            g["lr"] = lr
        x, y = batch(train_ids, settings.batch_size)
        loss = F.cross_entropy(model(x).reshape(-1, cfg.vocab_size), y.reshape(-1))
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        losses.append(loss.item())
        if step % 100 == 0 or step == settings.steps - 1:
            vals.append((step, evaluate()))
            log(
                f"  {label} step {step:5d}  train {np.mean(losses[-50:]):.3f}  val {vals[-1][1]:.3f}  ({time.perf_counter() - t0:.0f}s)"
            )
    return TrainResult(export(model, cfg), losses, vals, time.perf_counter() - t0)


def save_result(result: TrainResult, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    result.model.save(path)

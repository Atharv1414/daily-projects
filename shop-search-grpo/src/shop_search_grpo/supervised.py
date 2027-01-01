"""Learning from the log without labels, then from labelled examples."""

from __future__ import annotations

import numpy as np
import torch
from torch.nn import functional as F

from .batches import pad_programs, pad_prompts, token_log_probs
from .network import TinyGPT


def read_the_log(
    model: TinyGPT, prompts: list[list[int]], steps: int, seed: int, batch: int = 128
) -> float:
    """Ordinary next-word training on searches alone, so words gain meaning from company."""
    rng = np.random.default_rng(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-3, weight_decay=0.01)
    loss = torch.tensor(0.0)
    for _ in range(steps):
        ids = pad_prompts([prompts[i] for i in rng.integers(len(prompts), size=batch)])
        logits = model(ids)[:, :-1]
        loss = F.cross_entropy(logits.flatten(0, 1), ids[:, 1:].flatten(), ignore_index=0)
        opt.zero_grad()
        loss.backward()
        opt.step()
    return loss.item()


def example_loss(model: TinyGPT, picked: list[tuple[list[int], list[int]]]) -> torch.Tensor:
    """How surprised the model is by the right programs. The search itself is not scored."""
    prompts, programs = pad_prompts([p for p, _ in picked]), pad_programs([q for _, q in picked])
    return -token_log_probs(model, prompts, programs).sum() / (programs != 0).sum()


def learn_examples(
    model: TinyGPT,
    examples: list[tuple[list[int], list[int]]],
    steps: int,
    seed: int,
    lr: float = 1e-3,
    batch: int = 64,
) -> float:
    """Copies labelled programs."""
    rng = np.random.default_rng(seed)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.05)
    loss = torch.tensor(0.0)
    for step in range(steps):
        for group in opt.param_groups:
            group["lr"] = lr * min(1.0, (step + 1) / 20) * (1 - 0.9 * step / steps)
        picked = [examples[i] for i in rng.integers(len(examples), size=batch)]
        loss = example_loss(model, picked)
        opt.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
    return loss.item()

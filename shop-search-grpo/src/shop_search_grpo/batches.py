"""Padding, sampling and log probabilities, shared by every way of training."""

from __future__ import annotations

import torch
from torch.nn import functional as F

from .network import TinyGPT

LONGEST_PROGRAM = 13


def pad_prompts(prompts: list[list[int]]) -> torch.Tensor:
    width = max(map(len, prompts))
    return torch.tensor([[0] * (width - len(p)) + p for p in prompts])


def pad_programs(programs: list[list[int]]) -> torch.Tensor:
    width = max(map(len, programs))
    return torch.tensor([p + [0] * (width - len(p)) for p in programs])


def token_log_probs(model: TinyGPT, prompts: torch.Tensor, programs: torch.Tensor) -> torch.Tensor:
    """The log probability of each program token. Zero where there is only padding."""
    logits = model(torch.cat([prompts, programs], 1))[:, prompts.shape[1] - 1 : -1]
    chosen = F.log_softmax(logits, -1).gather(2, programs[..., None])[..., 0]
    return chosen * (programs != 0)


@torch.no_grad()
def generate(
    model: TinyGPT,
    prompts: torch.Tensor,
    end: int,
    generator: torch.Generator | None = None,
    temperature: float = 1.0,
) -> torch.Tensor:
    """Writes a program for each prompt: the likeliest one, or a random one given a generator."""
    ids = prompts
    finished = torch.zeros(len(prompts), dtype=torch.bool)
    past: list[dict] = [{} for _ in model.blocks]
    for _ in range(LONGEST_PROGRAM):
        logits = model(ids, past)[:, -1]
        logits[:, 0] = -torch.inf
        if generator is None:
            step = logits.argmax(-1)
        else:
            chances = F.softmax(logits / temperature, -1)
            step = torch.multinomial(chances, 1, generator=generator)[:, 0]
        step = torch.where(finished, torch.zeros_like(step), step)
        ids = torch.cat([ids, step[:, None]], 1)
        finished |= step == end
        if finished.all():
            break
    return ids[:, prompts.shape[1] :]


def rows(programs: torch.Tensor) -> list[list[int]]:
    """Back to plain lists, without padding."""
    return [[i for i in row if i] for row in programs.tolist()]

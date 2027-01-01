"""Two ways to learn from outcomes: GRPO, and its simpler rival, keeping what worked."""

from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import torch

from .batches import generate, pad_prompts, rows, token_log_probs
from .network import TinyGPT
from .rewards import Judge
from .supervised import example_loss, learn_examples
from .tokens import Vocabulary


@dataclass(frozen=True)
class Feedback:
    """One search from the log and the products its shopper was happy with. Not what they meant."""

    prompt: list[int]
    wanted: np.ndarray


@dataclass(frozen=True)
class GrpoSettings:
    steps: int = 400
    searches: int = 32
    tries: int = 8  # programs sampled for each search
    passes: int = 2  # times each batch of samples is learned from
    lr: float = 3e-4
    clip: float = 0.2
    leash: float = 0.02  # how hard the model is held near where it started
    rehearse: float = 0.5  # weight of the labelled examples, practised alongside
    temperature: float = 1.0  # above 1, tries are more adventurous
    by_spread: bool = False  # divide by the group's spread, as the original GRPO does

    @property
    def samples(self) -> int:
        return self.steps * self.searches * self.tries


def advantages(rewards: np.ndarray, by_spread: bool = False) -> np.ndarray:
    """Each try against the average of its own group. If all did equally well, there is no lesson.

    Dividing by the spread turns a tiny difference into a full-strength lesson. With noisy outcomes,
    tiny differences are mostly noise, so by default the plain difference is used, scaled by 3 to
    bring it to about the same size.
    """
    spread = rewards.std(1, keepdims=True)
    gap = rewards - rewards.mean(1, keepdims=True)
    return np.where(spread > 1e-6, gap / (spread + 1e-4) if by_spread else 3 * gap, 0)


def grpo_loss(
    new: torch.Tensor,
    old: torch.Tensor,
    start: torch.Tensor,
    advantage: torch.Tensor,
    real: torch.Tensor,
    settings: GrpoSettings,
) -> torch.Tensor:
    """Clipped policy gradient plus a penalty for drifting from the starting model.

    The drift is the unbiased, always positive estimate of KL: ``exp(d) - d - 1``.
    """
    ratio = (new - old).exp()
    kept = ratio.clamp(1 - settings.clip, 1 + settings.clip)
    gain = torch.minimum(ratio * advantage[:, None], kept * advantage[:, None])
    gap = start - new
    drift = gap.exp() - gap - 1
    per_token = (gain - settings.leash * drift) * real
    return -(per_token.sum(1) / real.sum(1)).mean()


def _sample(
    model: TinyGPT,
    batch: list[Feedback],
    tries: int,
    words: Vocabulary,
    judge: Judge,
    generator: torch.Generator,
    temperature: float,
) -> tuple[torch.Tensor, torch.Tensor, np.ndarray]:
    prompts = pad_prompts([f.prompt for f in batch]).repeat_interleave(tries, 0)
    programs = generate(model, prompts, words.index["<end>"], generator, temperature)
    rewards = [
        judge.score(words.decode(row), batch[i // tries].wanted)
        for i, row in enumerate(rows(programs))
    ]
    return prompts, programs, np.array(rewards).reshape(len(batch), tries)


def train_grpo(
    model: TinyGPT,
    feedback: list[Feedback],
    examples: list[tuple[list[int], list[int]]],
    words: Vocabulary,
    judge: Judge,
    settings: GrpoSettings,
    seed: int,
) -> list[float]:
    """Improves ``model`` in place. Returns the average reward at each step."""
    rng = np.random.default_rng(seed)
    generator = torch.Generator().manual_seed(seed)
    start = copy.deepcopy(model).requires_grad_(False)
    opt = torch.optim.AdamW(model.parameters(), lr=settings.lr, weight_decay=0.0)
    history = []
    for step in range(settings.steps):
        for group in opt.param_groups:
            group["lr"] = settings.lr * (1 - 0.8 * step / settings.steps)
        batch = [feedback[i] for i in rng.integers(len(feedback), size=settings.searches)]
        prompts, programs, rewards = _sample(
            model, batch, settings.tries, words, judge, generator, settings.temperature
        )
        history.append(float(rewards.mean()))
        advantage = advantages(rewards, settings.by_spread).reshape(-1)
        useful = torch.from_numpy(np.flatnonzero(advantage))
        if len(useful) == 0:
            continue
        prompts, programs = prompts[useful], programs[useful]
        signal = torch.from_numpy(advantage).float()[useful]
        real = programs != 0
        with torch.no_grad():
            old = token_log_probs(model, prompts, programs)
            anchor = token_log_probs(start, prompts, programs)
        for _ in range(settings.passes):
            new = token_log_probs(model, prompts, programs)
            loss = grpo_loss(new, old, anchor, signal, real, settings)
            if settings.rehearse:
                picked = [examples[i] for i in rng.integers(len(examples), size=32)]
                loss = loss + settings.rehearse * example_loss(model, picked)
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
    return history


def train_keep_best(
    model: TinyGPT,
    feedback: list[Feedback],
    examples: list[tuple[list[int], list[int]]],
    words: Vocabulary,
    judge: Judge,
    settings: GrpoSettings,
    seed: int,
    rounds: int = 4,
    good: float = 0.999,
) -> list[float]:
    """Rejection sampling: try, keep the programs that were exactly right, and copy them.

    It gets the same number of tries as GRPO and about as many gradient steps.
    """
    rng = np.random.default_rng(seed)
    generator = torch.Generator().manual_seed(seed)
    kept: dict[tuple[int, ...], list[int]] = {}
    per_round = settings.steps * settings.searches // rounds
    history = []
    for r in range(rounds):
        picks = rng.integers(len(feedback), size=per_round)
        found = []
        for i in range(0, per_round, settings.searches):
            batch = [feedback[j] for j in picks[i : i + settings.searches]]
            _, programs, rewards = _sample(
                model, batch, settings.tries, words, judge, generator, settings.temperature
            )
            found.append(rewards.mean())
            program_rows = rows(programs)
            for b, item in enumerate(batch):
                best = int(rewards[b].argmax())
                if rewards[b, best] >= good:
                    kept[tuple(item.prompt)] = program_rows[b * settings.tries + best]
        history.append(float(np.mean(found)))
        lessons = examples + [(list(p), q) for p, q in kept.items()]
        learn_examples(
            model, lessons, settings.steps * settings.passes // rounds, seed + r, lr=settings.lr * 2
        )
    return history

"""Greedy decoding, and speculative decoding with three kinds of drafter.

Speculative decoding: a cheap drafter guesses k tokens, the expensive target model scores all k
in one forward pass, and the longest prefix the target agrees with is kept, plus one token from
the target itself. Greedy speculative decoding returns exactly what plain greedy decoding would.
Speculative *sampling* (Leviathan et al., Chen et al., 2023) accepts a drafted token with
probability min(1, p/q) and otherwise resamples from the normalised residual max(0, p - q), which
makes the output distribution exactly the target's (proved in tests).
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol

import numpy as np

from .engine import KVCache, TinyGPT, softmax
from .ngram import NGramModel


@dataclass
class DecodeStats:
    method: str
    new_tokens: int = 0
    target_calls: int = 0
    draft_calls: int = 0
    proposed: int = 0
    accepted: int = 0
    seconds: float = 0.0
    accepted_per_round: list[int] = field(default_factory=list)

    @property
    def acceptance(self) -> float:
        return self.accepted / self.proposed if self.proposed else 0.0

    @property
    def tokens_per_call(self) -> float:
        return self.new_tokens / self.target_calls if self.target_calls else 0.0


class Drafter(Protocol):
    name: str

    def propose(self, context: list[int], k: int) -> list[int]: ...


class ModelDrafter:
    """A small transformer that guesses ahead. Keeps its own cache in step with the committed text."""

    def __init__(self, model: TinyGPT):
        self.model = model
        self.name = "draft model"
        self.cache: KVCache = model.new_cache()
        self.synced: list[int] = []

    def _logits_for_last(self, context: list[int]) -> np.ndarray:
        common = 0
        for a, b in zip(self.synced, context, strict=False):
            if a != b:
                break
            common += 1
        keep = min(common, len(context) - 1, self.cache.length)
        self.cache.truncate(keep)
        logits = self.model.forward(context[keep:], self.cache)[-1]
        self.synced = list(context)
        return logits

    def _room(self, context: list[int], k: int) -> int:
        return max(0, min(k, self.model.cfg.context - len(context)))

    def propose(self, context: list[int], k: int) -> list[int]:
        k = self._room(context, k)
        if k == 0:
            return []
        logits = self._logits_for_last(context)
        out = [int(np.argmax(logits))]
        while len(out) < k:
            logits = self.model.forward([out[-1]], self.cache)[-1]
            self.synced.append(out[-1])
            out.append(int(np.argmax(logits)))
        return out

    def propose_sample(
        self, context: list[int], k: int, temperature: float, rng: np.random.Generator
    ) -> tuple[list[int], list[np.ndarray]]:
        k = self._room(context, k)
        if k == 0:
            return [], []
        logits = self._logits_for_last(context)
        out, qs = [], []
        while True:
            q = softmax(logits / temperature)
            tok = int(rng.choice(len(q), p=q))
            out.append(tok)
            qs.append(q)
            if len(out) == k:
                return out, qs
            logits = self.model.forward([tok], self.cache)[-1]
            self.synced.append(tok)


class NGramDrafter:
    """The n-gram baseline as a drafter: no neural network, almost free to run."""

    def __init__(self, model: NGramModel):
        self.model = model
        self.name = "n-gram drafter"

    def propose(self, context: list[int], k: int) -> list[int]:
        return self.model.greedy(context, k)

    def propose_sample(
        self, context: list[int], k: int, temperature: float, rng: np.random.Generator
    ) -> tuple[list[int], list[np.ndarray]]:
        ctx, out, qs = list(context), [], []
        for _ in range(k):
            q = self.model.distribution(ctx) ** (1.0 / temperature)
            q = q / q.sum()
            tok = int(rng.choice(len(q), p=q))
            out.append(tok)
            qs.append(q)
            ctx.append(tok)
        return out, qs


class PromptLookupDrafter:
    """Prompt lookup decoding: find the latest earlier occurrence of the last few tokens and propose
    what followed it. No model at all; strong when replies repeat their own phrases."""

    def __init__(self, max_ngram: int = 3, min_ngram: int = 1):
        self.max_ngram, self.min_ngram = max_ngram, min_ngram
        self.name = "prompt lookup"

    def propose(self, context: list[int], k: int) -> list[int]:
        for n in range(self.max_ngram, self.min_ngram - 1, -1):
            if len(context) <= n:
                continue
            tail = context[-n:]
            for start in range(len(context) - n - 1, -1, -1):
                if context[start : start + n] == tail:
                    follow = context[start + n : start + n + k]
                    if follow:
                        return follow
        return []


def _finish(
    tokens: list[int], new: list[int], eos: int | None, budget: int
) -> tuple[list[int], bool]:
    """Appends new tokens, stopping at end-of-reply or when the budget is spent."""
    done = False
    for t in new:
        if len(tokens) >= budget:
            return tokens, True
        tokens.append(t)
        if eos is not None and t == eos:
            done = True
            break
    return tokens, done or len(tokens) >= budget


def greedy(
    target: TinyGPT,
    prompt: list[int],
    max_new: int,
    eos: int | None = None,
    stop: set[int] | None = None,
) -> tuple[list[int], DecodeStats]:
    """Plain greedy decoding with a KV cache: one target call per token."""
    return speculative_greedy(
        target, None, prompt, max_new, k=0, eos=eos, stop=stop, method="greedy (KV cache)"
    )


def greedy_no_cache(
    target: TinyGPT, prompt: list[int], max_new: int, eos: int | None = None
) -> tuple[list[int], DecodeStats]:
    """Recomputes the whole sequence for every token: what a naive implementation does."""
    stats = DecodeStats("greedy (no cache)")
    t0 = time.perf_counter()
    seq, out = list(prompt), []
    while len(out) < max_new and len(seq) < target.cfg.context:
        tok = int(np.argmax(target.logits_full(seq)[-1]))
        stats.target_calls += 1
        out.append(tok)
        seq.append(tok)
        if eos is not None and tok == eos:
            break
    stats.new_tokens, stats.seconds = len(out), time.perf_counter() - t0
    return out, stats


def speculative_greedy(
    target: TinyGPT,
    drafter: Drafter | None,
    prompt: list[int],
    max_new: int,
    k: int = 4,
    eos: int | None = None,
    stop: set[int] | None = None,
    adaptive: bool = False,
    k_max: int = 8,
    method: str | None = None,
) -> tuple[list[int], DecodeStats]:
    """Greedy speculative decoding. Output is identical to `greedy` for any drafter.

    The target cache holds every committed token except the newest ("pending") one. Each round
    feeds [pending] + draft to the target, so the row for pending checks the first guess, the row
    for guess i checks guess i + 1, and the last row gives a bonus token if every guess was right.
    `stop` tokens end the output like EOS (used by autocomplete to stop at a line break).
    """
    if not prompt:
        raise ValueError("prompt must contain at least one token")
    if k < 0 or k_max < 1:
        raise ValueError("k must be >= 0 and k_max >= 1")
    stats = DecodeStats(method or (f"speculative ({drafter.name})" if drafter else "greedy"))
    draft_calls_before = getattr(getattr(drafter, "model", None), "counter", None)
    draft_before = draft_calls_before.calls if hasattr(draft_calls_before, "calls") else 0
    t0 = time.perf_counter()
    cache = target.new_cache()
    if len(prompt) > 1:
        target.forward(prompt[:-1], cache)
    pending = prompt[-1]
    committed = list(prompt)
    out: list[int] = []
    budget = max_new
    ends = set(stop or ())
    if eos is not None:
        ends.add(eos)
    current_k = k
    while len(out) < budget:
        room = target.cfg.context - cache.length - 1
        if room < 0:
            break
        want = min(current_k, room, budget - len(out) - 1) if drafter else 0
        draft = drafter.propose(committed, want) if drafter and want > 0 else []
        draft = draft[:want]
        logits = target.forward([pending, *draft], cache)
        stats.target_calls += 1
        preds = logits.argmax(axis=-1)
        j = 0
        while j < len(draft) and draft[j] == preds[j]:
            j += 1
        stats.proposed += len(draft)
        stats.accepted += j
        if draft:
            stats.accepted_per_round.append(j)
        new = [*draft[:j], int(preds[j])]
        cache.truncate(cache.length - len(draft) + j)
        pending = new[-1]
        before = len(out)
        out, done = _finish(out, new, None, budget)
        committed.extend(out[before:])
        hit = next((i for i, t in enumerate(out[before:]) if t in ends), None)
        if hit is not None:
            out = out[: before + hit + 1]
            break
        if done:
            break
        if adaptive and drafter:
            current_k = min(k_max, current_k + 1) if j == len(draft) else max(1, j + 1)
    stats.new_tokens = len(out)
    stats.seconds = time.perf_counter() - t0
    if drafter is not None and hasattr(drafter, "model") and hasattr(drafter.model, "counter"):
        stats.draft_calls = drafter.model.counter.calls - draft_before
    return out, stats


def accept_reject_distribution(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    """Exact output distribution of one speculative-sampling step, for checking the maths.

    Draft x ~ q is kept with probability min(1, p(x)/q(x)); otherwise a token is drawn from
    residual = max(0, p - q) normalised. P(out = y) = q(y) min(1, p(y)/q(y)) + P(reject) r(y),
    which simplifies to p(y). Returned so tests can assert it equals p.
    """
    keep = np.minimum(p, q)
    reject = 1.0 - keep.sum()
    return keep + reject * residual(p, q)


def residual(p: np.ndarray, q: np.ndarray) -> np.ndarray:
    r = np.maximum(p - q, 0.0)
    s = r.sum()
    return r / s if s > 0 else p


def speculative_sample(
    target: TinyGPT,
    drafter: ModelDrafter | NGramDrafter,
    prompt: list[int],
    max_new: int,
    k: int = 4,
    temperature: float = 0.8,
    seed: int = 0,
    eos: int | None = None,
) -> tuple[list[int], DecodeStats]:
    """Speculative sampling: same output distribution as sampling the target at `temperature`."""
    if temperature <= 0:
        raise ValueError("temperature must be positive; use speculative_greedy for greedy decoding")
    rng = np.random.default_rng(seed)
    stats = DecodeStats(f"speculative sampling ({drafter.name})")
    t0 = time.perf_counter()
    cache = target.new_cache()
    if len(prompt) > 1:
        target.forward(prompt[:-1], cache)
    pending, committed, out = prompt[-1], list(prompt), []
    while len(out) < max_new:
        room = target.cfg.context - cache.length - 1
        if room < 0:
            break
        want = min(k, room, max_new - len(out) - 1)
        draft, qs = (
            drafter.propose_sample(committed, want, temperature, rng) if want > 0 else ([], [])
        )
        ps = softmax(target.forward([pending, *draft], cache) / temperature)
        stats.target_calls += 1
        new: list[int] = []
        for i, tok in enumerate(draft):
            if rng.random() < min(1.0, ps[i][tok] / qs[i][tok]):
                new.append(tok)
                continue
            new.append(int(rng.choice(len(ps[i]), p=residual(ps[i], qs[i]))))
            break
        else:
            new.append(int(rng.choice(len(ps[len(draft)]), p=ps[len(draft)])))
        accepted = len(new) - 1
        stats.proposed += len(draft)
        stats.accepted += accepted
        stats.accepted_per_round.append(accepted)
        cache.truncate(cache.length - len(draft) + accepted)
        pending = new[-1]
        before = len(out)
        out, done = _finish(out, new, eos, max_new)
        committed.extend(out[before:])
        if done:
            break
    stats.new_tokens, stats.seconds = len(out), time.perf_counter() - t0
    return out, stats

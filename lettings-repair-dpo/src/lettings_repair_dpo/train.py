"""Supervised fine-tuning (SFT), Direct Preference Optimisation (DPO) and batched decoding for TinyGPT."""

from __future__ import annotations

import copy
import random
import time
from collections import defaultdict
from dataclasses import dataclass, field

import torch
from torch.nn import functional as F

from .model import GPTConfig, TinyGPT, reply_logprob
from .tokenizer import Tokenizer


@dataclass(frozen=True)
class SFTConfig:
    epochs: int = 6
    batch_size: int = 64
    lr: float = 2e-3
    weight_decay: float = 0.05
    seed: int = 0


@dataclass(frozen=True)
class DPOConfig:
    beta: float = 0.1
    epochs: int = 2
    batch_size: int = 32
    lr: float = 5e-5
    # Weight of an extra negative log-likelihood term on the chosen reply ("DPO + NLL", as in RPO).
    # Zero is plain DPO. A small anchor stops the policy lowering both replies' probability at once.
    nll_weight: float = 0.0
    seed: int = 0


@dataclass
class TrainLog:
    steps: list[int] = field(default_factory=list)
    loss: list[float] = field(default_factory=list)
    reward_accuracy: list[float] = field(default_factory=list)
    margin: list[float] = field(default_factory=list)
    seconds: float = 0.0


def seed_everything(seed: int) -> None:
    random.seed(seed)
    torch.manual_seed(seed)


def collate(
    tok: Tokenizer, pairs: list[tuple[str, str]]
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    """Right-pads ``<bos> prompt <sep> reply <eos>`` sequences. Returns ids, reply mask, padding mask."""
    encoded = [tok.pair(p, r) for p, r in pairs]
    width = max(len(ids) for ids, _ in encoded)
    ids = torch.full((len(encoded), width), tok.pad, dtype=torch.long)
    reply = torch.zeros((len(encoded), width))
    pad = torch.zeros((len(encoded), width), dtype=torch.bool)
    for row, (seq, start) in enumerate(encoded):
        ids[row, : len(seq)] = torch.tensor(seq)
        reply[row, start : len(seq)] = 1.0
        pad[row, : len(seq)] = True
    return ids, reply, pad


def train_sft(
    tok: Tokenizer, pairs: list[tuple[str, str]], model_cfg: GPTConfig, cfg: SFTConfig = SFTConfig()
) -> tuple[TinyGPT, TrainLog]:
    """Next-token cross-entropy on the reply tokens only (the prompt is context, not a target)."""
    seed_everything(cfg.seed)
    model = TinyGPT(model_cfg)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    total = cfg.epochs * ((len(pairs) + cfg.batch_size - 1) // cfg.batch_size)
    sched = torch.optim.lr_scheduler.OneCycleLR(
        opt, max_lr=cfg.lr, total_steps=total, pct_start=0.1
    )
    log = TrainLog()
    start = time.perf_counter()
    rng = random.Random(cfg.seed)
    step = 0
    model.train()
    for _ in range(cfg.epochs):
        order = list(range(len(pairs)))
        rng.shuffle(order)
        for i in range(0, len(order), cfg.batch_size):
            ids, reply, pad = collate(tok, [pairs[j] for j in order[i : i + cfg.batch_size]])
            logits = model(ids[:, :-1], pad[:, :-1])
            ce = F.cross_entropy(
                logits.reshape(-1, logits.size(-1)), ids[:, 1:].reshape(-1), reduction="none"
            )
            mask = reply[:, 1:].reshape(-1)
            loss = (ce * mask).sum() / mask.sum()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1
            if step % 20 == 0 or step == total:
                log.steps.append(step)
                log.loss.append(float(loss.detach()))
    log.seconds = time.perf_counter() - start
    model.eval()
    return model, log


@torch.no_grad()
def sequence_logprobs(
    model: TinyGPT, tok: Tokenizer, pairs: list[tuple[str, str]], batch_size: int = 128
) -> torch.Tensor:
    model.eval()
    out = []
    for i in range(0, len(pairs), batch_size):
        ids, reply, pad = collate(tok, pairs[i : i + batch_size])
        out.append(reply_logprob(model, ids, reply, pad))
    return torch.cat(out)


def dpo_loss(
    policy_w: torch.Tensor,
    policy_l: torch.Tensor,
    ref_w: torch.Tensor,
    ref_l: torch.Tensor,
    beta: float,
) -> tuple[torch.Tensor, torch.Tensor]:
    """Mean DPO loss and per-pair reward margins (matches ``dpo_math.dpo_loss``)."""
    margin = beta * ((policy_w - ref_w) - (policy_l - ref_l))
    return -F.logsigmoid(margin).mean(), margin


def train_dpo(
    reference: TinyGPT,
    tok: Tokenizer,
    prompts: list[str],
    chosen: list[str],
    rejected: list[str],
    cfg: DPOConfig = DPOConfig(),
) -> tuple[TinyGPT, TrainLog]:
    """Starts the policy from the reference (the SFT model) and pushes it towards ``chosen`` and away from
    ``rejected`` for the same prompt, measured relative to the frozen reference."""
    if not (len(prompts) == len(chosen) == len(rejected)) or not prompts:
        raise ValueError("need equal, non-empty lists of prompts, chosen and rejected replies")
    seed_everything(cfg.seed)
    ref_w = sequence_logprobs(reference, tok, list(zip(prompts, chosen, strict=True)))
    ref_l = sequence_logprobs(reference, tok, list(zip(prompts, rejected, strict=True)))
    policy = copy.deepcopy(reference)
    policy.train()
    opt = torch.optim.AdamW(policy.parameters(), lr=cfg.lr, weight_decay=0.0)
    log = TrainLog()
    rng = random.Random(cfg.seed)
    start = time.perf_counter()
    step = 0
    for _ in range(cfg.epochs):
        order = list(range(len(prompts)))
        rng.shuffle(order)
        for i in range(0, len(order), cfg.batch_size):
            batch = order[i : i + cfg.batch_size]
            ids_w, rep_w, pad_w = collate(tok, [(prompts[j], chosen[j]) for j in batch])
            ids_l, rep_l, pad_l = collate(tok, [(prompts[j], rejected[j]) for j in batch])
            pw = reply_logprob(policy, ids_w, rep_w, pad_w)
            pl = reply_logprob(policy, ids_l, rep_l, pad_l)
            loss, margin = dpo_loss(pw, pl, ref_w[batch], ref_l[batch], cfg.beta)
            if cfg.nll_weight > 0:
                loss = loss + cfg.nll_weight * (-pw.sum() / rep_w[:, 1:].sum())
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), 1.0)
            opt.step()
            step += 1
            if step % 10 == 0:
                log.steps.append(step)
                log.loss.append(float(loss.detach()))
                log.reward_accuracy.append(float((margin.detach() > 0).float().mean()))
                log.margin.append(float(margin.detach().mean()))
    log.seconds = time.perf_counter() - start
    policy.eval()
    return policy, log


@torch.no_grad()
def generate(
    model: TinyGPT,
    tok: Tokenizer,
    prompts: list[str],
    temperature: float = 0.0,
    max_new: int = 90,
    seed: int = 0,
    batch_size: int = 256,
) -> list[str]:
    """Greedy (temperature 0) or sampled decoding. Prompts are bucketed by length so no left padding is
    needed (positions then match training exactly)."""
    model.eval()
    gen = torch.Generator().manual_seed(seed)
    buckets: dict[int, list[int]] = defaultdict(list)
    encoded = [tok.pair(p)[0] for p in prompts]
    for i, ids in enumerate(encoded):
        buckets[len(ids)].append(i)
    out: list[str] = [""] * len(prompts)
    for length, members in sorted(buckets.items()):
        for k in range(0, len(members), batch_size):
            rows = members[k : k + batch_size]
            ids = torch.tensor([encoded[r] for r in rows])
            done = torch.zeros(len(rows), dtype=torch.bool)
            steps = min(max_new, model.cfg.context - length)
            for _ in range(steps):
                logits = model(ids)[:, -1, :]
                logits[:, tok.pad] = -float("inf")
                logits[:, tok.bos] = -float("inf")
                if temperature > 0:
                    probs = F.softmax(logits / temperature, dim=-1)
                    nxt = torch.multinomial(probs, 1, generator=gen).squeeze(1)
                else:
                    nxt = logits.argmax(-1)
                nxt = torch.where(done, torch.full_like(nxt, tok.eos), nxt)
                ids = torch.cat([ids, nxt[:, None]], dim=1)
                done |= nxt == tok.eos
                if bool(done.all()):
                    break
            for row, seq in zip(rows, ids.tolist(), strict=True):
                out[row] = tok.decode(seq[length:])
    return out

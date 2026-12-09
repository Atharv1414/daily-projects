"""How good are the suggestions, and how fast can we produce them?

Quality: perplexity, and a simulated adviser typing replies with autocomplete on. At every word
boundary the system suggests up to a few words; the adviser presses Tab to accept the longest
correct prefix, or types the next word. Keystroke savings = 1 - keys pressed / characters.

Speed: the same continuations decoded by plain greedy decoding (with and without a KV cache) and
by speculative decoding with each drafter. Greedy speculative decoding must give byte-identical
output to plain greedy decoding, so it is checked on every reply.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass

import numpy as np

from .decoding import (
    DecodeStats,
    ModelDrafter,
    NGramDrafter,
    PromptLookupDrafter,
    greedy,
    greedy_no_cache,
    speculative_greedy,
    speculative_sample,
)
from .engine import TinyGPT, softmax
from .ngram import NGramModel
from .tokenizer import EOS, PATTERN, BPETokenizer


def model_perplexity(model: TinyGPT, sequences: list[list[int]]) -> float:
    nll, n = 0.0, 0
    for seq in sequences:
        seq = seq[: model.cfg.context]
        logp = np.log(softmax(model.logits_full(seq[:-1])) + 1e-12)
        nll -= float(logp[np.arange(len(seq) - 1), seq[1:]].sum())
        n += len(seq) - 1
    return float(np.exp(nll / n))


def ngram_perplexity(model: NGramModel, sequences: list[list[int]]) -> float:
    nll = -sum(model.log_prob(s) for s in sequences)
    return float(np.exp(nll / sum(len(s) - 1 for s in sequences)))


@dataclass
class TypingResult:
    name: str
    characters: int
    keystrokes: int
    suggestions: int
    first_word_correct: int
    words_accepted: int

    @property
    def keystroke_savings(self) -> float:
        return 1 - self.keystrokes / self.characters

    @property
    def next_word_accuracy(self) -> float:
        return self.first_word_correct / self.suggestions


Suggester = Callable[[list[int], int], list[int]]


def simulate_typing(
    name: str,
    tok: BPETokenizer,
    texts: list[str],
    suggest: Suggester,
    max_tokens: int = 10,
    start_chunk: int = 3,
) -> TypingResult:
    """Replays each reply chunk by chunk (a chunk is a word with its leading space, or punctuation).

    `suggest(prefix_ids, max_tokens)` returns token ids; only whole chunks count, so a suggestion
    that ends mid-word offers nothing for that word. The first few chunks (the greeting) are typed.
    """
    res = TypingResult(name, 0, 0, 0, 0, 0)
    for text in texts:
        chunks = PATTERN.findall(text)
        ids_per_chunk = [tok.encode(c) for c in chunks]
        res.characters += sum(len(c) for c in chunks)
        i = 0
        prefix: list[int] = []
        while i < len(chunks):
            if i < start_chunk:
                res.keystrokes += len(chunks[i])
                prefix += ids_per_chunk[i]
                i += 1
                continue
            res.suggestions += 1
            proposed = PATTERN.findall(
                tok.decode([t for t in suggest(prefix, max_tokens) if t != EOS])
            )
            whole = (
                proposed[:-1] if proposed else []
            )  # the last chunk may be cut off by the token limit
            n = 0
            while n < len(whole) and i + n < len(chunks) and whole[n] == chunks[i + n]:
                n += 1
            if n:
                res.first_word_correct += 1
                res.words_accepted += n
                res.keystrokes += 1  # Tab
                for c in range(i, i + n):
                    prefix += ids_per_chunk[c]
                i += n
            else:
                res.keystrokes += len(chunks[i])
                prefix += ids_per_chunk[i]
                i += 1
    return res


def gpt_suggester(model: TinyGPT, stop: set[int] | None = None) -> Suggester:
    """Greedy suggestions from the transformer, stopping at a line break or end of reply."""

    def suggest(prefix: list[int], max_tokens: int) -> list[int]:
        if not prefix:
            return []
        prefix = prefix[-(model.cfg.context - max_tokens - 1) :]
        out, _ = speculative_greedy(model, None, prefix, max_tokens, k=0, eos=EOS, stop=stop)
        return out

    return suggest


def ngram_suggester(model: NGramModel) -> Suggester:
    def suggest(prefix: list[int], max_tokens: int) -> list[int]:
        return model.greedy(prefix, max_tokens) if prefix else []

    return suggest


@dataclass
class SpeedRow:
    method: str
    replies: int
    new_tokens: int
    target_calls: int
    draft_calls: int
    acceptance: float
    tokens_per_target_call: float
    seconds: float
    tokens_per_second: float
    identical_to_greedy: float

    def as_dict(self) -> dict:
        return asdict(self)


def _row(method: str, stats: list[DecodeStats], same: list[bool]) -> SpeedRow:
    new = sum(s.new_tokens for s in stats)
    calls = sum(s.target_calls for s in stats)
    secs = sum(s.seconds for s in stats)
    proposed = sum(s.proposed for s in stats)
    return SpeedRow(
        method,
        len(stats),
        new,
        calls,
        sum(s.draft_calls for s in stats),
        round(sum(s.accepted for s in stats) / proposed, 4) if proposed else 0.0,
        round(new / calls, 3) if calls else 0.0,
        round(secs, 3),
        round(new / secs, 1) if secs else 0.0,
        round(float(np.mean(same)), 4) if same else 1.0,
    )


def speed_benchmark(
    target: TinyGPT,
    draft: TinyGPT,
    ngram: NGramModel,
    prompts: list[list[int]],
    max_new: int = 120,
    k: int = 4,
    include_no_cache: bool = True,
) -> tuple[list[SpeedRow], dict[int, SpeedRow]]:
    """Decodes every prompt with each method; returns the main table and a sweep over draft length."""
    ref_out, ref_stats = [], []
    for p in prompts:
        o, s = greedy(target, p, max_new, eos=EOS)
        ref_out.append(o)
        ref_stats.append(s)
    rows = [_row("greedy, KV cache (reference)", ref_stats, [])]

    if include_no_cache:
        st, same = [], []
        for p, ref in zip(prompts[: max(1, len(prompts) // 4)], ref_out, strict=False):
            o, s = greedy_no_cache(target, p, max_new, eos=EOS)
            st.append(s)
            same.append(o == ref)
        rows.append(_row("greedy, no cache", st, same))

    def run(name: str, make, kk: int, adaptive: bool = False) -> SpeedRow:
        st, same = [], []
        for p, ref in zip(prompts, ref_out, strict=True):
            o, s = speculative_greedy(target, make(), p, max_new, k=kk, eos=EOS, adaptive=adaptive)
            st.append(s)
            same.append(o == ref)
        return _row(name, st, same)

    rows.append(run(f"speculative, draft model (k={k})", lambda: ModelDrafter(draft), k))
    rows.append(
        run("speculative, draft model (adaptive k)", lambda: ModelDrafter(draft), k, adaptive=True)
    )
    rows.append(run(f"speculative, n-gram drafter (k={k})", lambda: NGramDrafter(ngram), k))
    rows.append(run(f"speculative, prompt lookup (k={k})", lambda: PromptLookupDrafter(), k))
    sweep = {
        kk: run(f"draft model k={kk}", lambda: ModelDrafter(draft), kk) for kk in (1, 2, 3, 4, 6, 8)
    }
    return rows, sweep


def sampling_benchmark(
    target: TinyGPT,
    draft: TinyGPT,
    ngram: NGramModel,
    prompts: list[list[int]],
    max_new: int = 120,
    k: int = 4,
    temperature: float = 0.8,
) -> list[dict]:
    """Speculative sampling: acceptance falls as temperature rises, because p and q disagree more."""
    rows = []
    for name, make in (
        ("draft model", lambda: ModelDrafter(draft)),
        ("n-gram drafter", lambda: NGramDrafter(ngram)),
    ):
        st = [
            speculative_sample(
                target, make(), p, max_new, k=k, temperature=temperature, seed=i, eos=EOS
            )[1]
            for i, p in enumerate(prompts)
        ]
        row = _row(f"speculative sampling, {name} (T={temperature})", st, [])
        d = row.as_dict()
        # Sampled output is random, so "identical to greedy" does not apply; draft calls are not counted here.
        d.pop("identical_to_greedy")
        d.pop("draft_calls")
        rows.append(d)
    return rows


def first_token_distribution_check(
    target: TinyGPT, draft: TinyGPT, prompt: list[int], temperature: float = 1.0, trials: int = 3000
) -> dict:
    """Empirical check on the trained models: the first sampled token's distribution under
    speculative sampling should match the target's own softmax (total variation near zero)."""
    p = softmax(target.logits_full(prompt)[-1] / temperature)
    counts = np.zeros_like(p)
    for i in range(trials):
        out, _ = speculative_sample(
            target, ModelDrafter(draft), prompt, 1, k=3, temperature=temperature, seed=10_000 + i
        )
        counts[out[0]] += 1
    emp = counts / trials
    # Noise floor: the same number of draws straight from the target, so the TV can be judged fairly.
    direct = (
        np.bincount(np.random.default_rng(1).choice(len(p), size=trials, p=p), minlength=len(p))
        / trials
    )
    return {
        "trials": trials,
        "total_variation_speculative": round(float(0.5 * np.abs(emp - p).sum()), 4),
        "total_variation_direct_sampling": round(float(0.5 * np.abs(direct - p).sum()), 4),
        "top_token_target_p": round(float(p.max()), 4),
        "top_token_empirical": round(float(emp[p.argmax()]), 4),
    }

"""The whole experiment, end to end: data, tokenizer, baseline, models, evaluation, report."""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .config import DRAFT, TARGET, TrainSettings, artifacts_dir
from .corpus import build_corpus
from .engine import TinyGPT, softmax
from .evaluate import (
    first_token_distribution_check,
    gpt_suggester,
    model_perplexity,
    ngram_perplexity,
    ngram_suggester,
    sampling_benchmark,
    simulate_typing,
    speed_benchmark,
)
from .ngram import NGramModel
from .tokenizer import BPETokenizer


class MissingArtifacts(FileNotFoundError):
    """Models have not been trained yet."""


def prepare(vocab_size: int = 512):
    corpus = build_corpus()
    tok = BPETokenizer.train([r.text for r in corpus["train"][:3000]], vocab_size)
    enc = {k: [tok.encode(r.text, eos=True) for r in v] for k, v in corpus.items()}
    ngram = NGramModel(tok.vocab_size, order=4).fit(enc["train"])
    return corpus, tok, enc, ngram


def train_models(out: Path, steps: int = 1000, log=print) -> dict:  # pragma: no cover - needs torch
    from .train import save_result, train

    _, tok, enc, _ = prepare()
    out.mkdir(parents=True, exist_ok=True)
    tok.save(out / "tokenizer.json")
    train_ids = np.array([t for s in enc["train"] for t in s], dtype=np.int64)
    val_ids = np.array([t for s in enc["val"] for t in s], dtype=np.int64)
    summary = {}
    for name, cfg in (("target", TARGET), ("draft", DRAFT)):
        log(f"training {name}: {cfg.parameter_count():,} parameters")
        result = train(
            cfg, train_ids, val_ids, TrainSettings(steps=steps, batch_size=16), label=name, log=log
        )
        save_result(result, out / f"{name}.npz")
        summary[name] = {
            "parameters": cfg.parameter_count(),
            "seconds": round(result.seconds, 1),
            "final_val_loss": round(result.val_loss[-1][1], 4),
            "val_curve": result.val_loss,
            "train_curve": [
                round(float(np.mean(result.train_loss[max(0, i - 25) : i + 1])), 4)
                for i in range(0, len(result.train_loss), 25)
            ],
        }
    (out / "training.json").write_text(json.dumps(summary, indent=1))
    return summary


def load_models(path: Path) -> tuple[TinyGPT, TinyGPT]:
    try:
        return TinyGPT.load(path / "target.npz"), TinyGPT.load(path / "draft.npz")
    except FileNotFoundError as e:
        raise MissingArtifacts(
            f"No trained models in {path}/. Run `reply-autocomplete train` first (needs the [train] extra)."
        ) from e


def evaluate_all(
    art: Path, reports: Path, replies_typing: int = 60, replies_speed: int = 40, log=print
) -> dict:
    corpus, tok, enc, ngram = prepare()
    target, draft = load_models(art)
    test = enc["test"]
    t0 = time.perf_counter()
    metrics: dict = {
        "tokenizer_vocab": tok.vocab_size,
        "corpus": {k: len(v) for k, v in corpus.items()},
    }
    metrics["models"] = {
        "target_parameters": target.cfg.parameter_count(),
        "draft_parameters": draft.cfg.parameter_count(),
        "target_bytes_fp32": target.nbytes(),
        "draft_bytes_fp32": draft.nbytes(),
    }
    if (art / "training.json").exists():
        metrics["training"] = {
            k: {kk: vv for kk, vv in v.items() if kk not in ("val_curve", "train_curve")}
            for k, v in json.loads((art / "training.json").read_text()).items()
        }

    log("perplexity on held-out replies")
    sample = test[:150]
    metrics["perplexity"] = {
        "target": round(model_perplexity(target, sample), 3),
        "draft": round(model_perplexity(draft, sample), 3),
        "ngram_4": round(ngram_perplexity(ngram, sample), 3),
    }

    log("simulated typing with autocomplete")
    texts = [r.text for r in corpus["test"][:replies_typing]]
    stop = {i for i in range(tok.vocab_size) if b"\n" in tok.vocab[i]}
    typing = []
    for name, fn in (
        ("tiny GPT (target)", gpt_suggester(target, stop)),
        ("tiny GPT (draft)", gpt_suggester(draft, stop)),
        ("4-gram baseline", ngram_suggester(ngram)),
    ):
        r = simulate_typing(name, tok, texts, fn)
        typing.append(
            {
                "model": name,
                "keystroke_savings": round(r.keystroke_savings, 4),
                "next_word_accuracy": round(r.next_word_accuracy, 4),
                "words_accepted": r.words_accepted,
                "suggestions": r.suggestions,
                "characters": r.characters,
                "keystrokes": r.keystrokes,
            }
        )
    metrics["typing"] = typing

    log("decoding speed")
    prompts = [s[: max(8, len(s) // 4)] for s in test[:replies_speed]]
    rows, sweep = speed_benchmark(target, draft, ngram, prompts)
    metrics["speed"] = [r.as_dict() for r in rows]
    metrics["draft_length_sweep"] = {str(k): v.as_dict() for k, v in sweep.items()}
    metrics["sampling"] = sampling_benchmark(target, draft, ngram, prompts[:20])
    log("checking speculative sampling's output distribution")
    # Check where the target is least sure of itself, otherwise any sampler looks exact.
    probe = test[0][:120]
    probs = softmax(target.logits_full(probe))
    entropy = -(probs * np.log(probs + 1e-12)).sum(-1)
    cut = int(np.argmax(entropy[4:])) + 5
    metrics["distribution_check"] = {
        "prompt_tokens": cut,
        "target_entropy_nats": round(float(entropy[cut - 1]), 3),
        **first_token_distribution_check(target, draft, probe[:cut]),
    }
    metrics["evaluation_seconds"] = round(time.perf_counter() - t0, 1)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "metrics.json").write_text(json.dumps(metrics, indent=1))
    from .report import write_charts

    write_charts(metrics, art, reports)
    return metrics


def demo(art: Path, max_new: int = 60) -> str:
    """One held-out reply: the adviser has typed the opening; show what each method writes next,
    with the speculative decoder's accepted drafts in [brackets]."""
    from .decoding import ModelDrafter, speculative_greedy
    from .tokenizer import EOS

    corpus, tok, _, _ = prepare()
    target, draft = load_models(art)
    text = corpus["test"][3].text
    first = text.index(". ") + 2
    # Greeting, thanks and the first sentence, which sets the topic. Cut before the space: in BPE
    # the space belongs to the next word, so a prompt ending in a bare space never occurs in training.
    cut = text.index(". ", first) + 1
    prompt = tok.encode(text[:cut])
    out, stats = speculative_greedy(target, ModelDrafter(draft), prompt, max_new, k=4, eos=EOS)
    lines = [
        f"Typed so far:\n{text[:cut]}",
        "",
        "Suggested continuation (speculative decoding, draft model, k=4):",
        tok.decode([t for t in out if t != EOS]),
        "",
    ]
    lines.append(
        f"{stats.new_tokens} tokens in {stats.target_calls} target calls ({stats.tokens_per_call:.2f} tokens per call), draft acceptance {stats.acceptance:.0%}, accepted per round {stats.accepted_per_round[:16]}"
    )
    lines.append("")
    lines.append("What the adviser actually wrote next:")
    lines.append(text[cut : cut + 200])
    return "\n".join(lines)


def run_all(train_first: bool = True, log=print) -> dict:  # pragma: no cover - full pipeline
    art = artifacts_dir()
    if train_first:
        train_models(art, log=log)
    return evaluate_all(art, Path("reports"), log=log)


def asjson(obj) -> str:
    return json.dumps(asdict(obj) if hasattr(obj, "__dataclass_fields__") else obj, indent=1)

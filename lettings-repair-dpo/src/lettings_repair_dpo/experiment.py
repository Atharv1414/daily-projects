"""The full experiment: train every system, decode the held-out reports, review every reply and write
metrics, samples and charts. Needs PyTorch (``pip install -e ".[train]"``)."""

from __future__ import annotations

import json
import random
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import torch

from .baseline import rules_reply
from .data import Dataset, Report, build_dataset, clean_reply
from .model import GPTConfig, TinyGPT, perplexity_per_token
from .reviewer import CHECKS, Review, review
from .stats import paired_bootstrap, rate, wilson
from .tokenizer import Tokenizer
from .train import DPOConfig, SFTConfig, TrainLog, generate, sequence_logprobs, train_dpo, train_sft


@dataclass(frozen=True)
class ExperimentConfig:
    n_train: int = 6000
    n_test: int = 600
    n_para: int = 400
    seed: int = 7
    sft: SFTConfig = SFTConfig(epochs=4)
    dpo_plain: DPOConfig = DPOConfig(lr=5e-5, epochs=2, nll_weight=0.0)
    dpo_anchored: DPOConfig = DPOConfig(lr=3e-4, epochs=3, nll_weight=1.0)
    beta_sweep: tuple[float, ...] = (0.03, 0.3)
    sample_temperature: float = 0.8
    threads: int = 4


SYSTEMS = {
    "rules": "Keyword rules + policy template (no learning)",
    "sft_raw": "SFT on the replies staff sent",
    "sft_corrected": "SFT on the log with every flawed reply replaced by its correction",
    "dpo_plain": "SFT raw + plain DPO on correction pairs",
    "dpo_nll": "SFT raw + DPO with an NLL anchor on the chosen reply",
}


def summarise(reviews: list[Review], replies: list[str]) -> dict:
    n = len(reviews)
    passed = sum(r.passed for r in reviews)
    lo, hi = wilson(passed, n)
    return {
        "n": n,
        "pass_rate": passed / n,
        "pass_ci": [lo, hi],
        "checks": {c: rate([getattr(r, c) for r in reviews]) for c in CHECKS},
        "mean_words": sum(len(x.split()) for x in replies) / max(1, n),
    }


def failure_breakdown(reviews: list[Review]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for r in reviews:
        for note in r.notes:
            key = note.split(",")[0] if note.startswith("stated") else note
            key = "wrong priority" if key.startswith("stated") else key
            counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


def run(
    out_dir: Path,
    cfg: ExperimentConfig = ExperimentConfig(),
    artifacts: Path | None = None,
    log=print,
) -> dict:
    torch.set_num_threads(cfg.threads)
    started = time.perf_counter()
    ds: Dataset = build_dataset(cfg.n_train, cfg.n_test, cfg.n_para, cfg.seed)
    tok = Tokenizer.fit(
        [e.report.text for e in ds.train]
        + [e.sent for e in ds.train]
        + [e.corrected for e in ds.train if e.corrected]
    )
    model_cfg = GPTConfig(vocab_size=len(tok))
    flawed = [e for e in ds.train if e.flaws]
    prompts = [e.report.text for e in flawed]
    chosen = [e.corrected for e in flawed]
    rejected = [e.sent for e in flawed]
    log(
        f"data: {len(ds.train)} logged replies, {len(flawed)} corrected ({len(flawed) / len(ds.train):.0%}); vocabulary {len(tok)}"
    )

    logs: dict[str, TrainLog] = {}
    models: dict[str, TinyGPT] = {}
    models["sft_raw"], logs["sft_raw"] = train_sft(
        tok, [(e.report.text, e.sent) for e in ds.train], model_cfg, cfg.sft
    )
    log(
        f"sft_raw trained in {logs['sft_raw'].seconds:.0f}s ({models['sft_raw'].n_params():,} parameters)"
    )
    models["sft_corrected"], logs["sft_corrected"] = train_sft(
        tok, [(e.report.text, e.corrected or e.sent) for e in ds.train], model_cfg, cfg.sft
    )
    log(f"sft_corrected trained in {logs['sft_corrected'].seconds:.0f}s")
    models["dpo_plain"], logs["dpo_plain"] = train_dpo(
        models["sft_raw"], tok, prompts, chosen, rejected, cfg.dpo_plain
    )
    log(f"dpo_plain trained in {logs['dpo_plain'].seconds:.0f}s")
    models["dpo_nll"], logs["dpo_nll"] = train_dpo(
        models["sft_raw"], tok, prompts, chosen, rejected, cfg.dpo_anchored
    )
    log(f"dpo_nll trained in {logs['dpo_nll'].seconds:.0f}s")

    sets = {"test_id": ds.test_id, "test_para": ds.test_para}
    results: dict[str, dict] = {name: {} for name in SYSTEMS}
    flags: dict[tuple[str, str, str], list[bool]] = {}
    replies_by: dict[tuple[str, str, str], list[str]] = {}
    for set_name, reports in sets.items():
        texts = [r.text for r in reports]
        for decoding in ("greedy", "sampled"):
            for name in SYSTEMS:
                if name == "rules":
                    replies = [
                        rules_reply(r, seed=0 if decoding == "greedy" else 1) for r in reports
                    ]
                else:
                    temperature = 0.0 if decoding == "greedy" else cfg.sample_temperature
                    replies = generate(
                        models[name], tok, texts, temperature=temperature, seed=cfg.seed
                    )
                reviews = [review(r, x) for r, x in zip(reports, replies, strict=True)]
                summary = summarise(reviews, replies)
                summary["failures"] = failure_breakdown(reviews)
                results[name].setdefault(set_name, {})[decoding] = summary
                flags[(name, set_name, decoding)] = [r.passed for r in reviews]
                replies_by[(name, set_name, decoding)] = replies
            log(
                f"{set_name} {decoding}: "
                + ", ".join(
                    f"{n} {results[n][set_name][decoding]['pass_rate']:.1%}" for n in SYSTEMS
                )
            )

    # How far each model drifted from fluent policy text: per-token perplexity of a clean reply it never saw.
    rng = random.Random(cfg.seed)
    reference_pairs = [(r.text, clean_reply(r, rng)) for r in ds.test_id]
    tokens = sum(len(tok.encode(reply)) + 1 for _, reply in reference_pairs)
    for name, model in models.items():
        total = float(sequence_logprobs(model, tok, reference_pairs).sum())
        results[name]["clean_reply_perplexity"] = perplexity_per_token(total, tokens)

    comparisons = {}
    for a, b in [
        ("sft_raw", "dpo_nll"),
        ("sft_corrected", "dpo_nll"),
        ("sft_raw", "dpo_plain"),
        ("rules", "dpo_nll"),
    ]:
        for set_name in sets:
            for decoding in ("greedy", "sampled"):
                mean, lo, hi = paired_bootstrap(
                    flags[(a, set_name, decoding)], flags[(b, set_name, decoding)], seed=cfg.seed
                )
                comparisons[f"{b} - {a} | {set_name} | {decoding}"] = {
                    "difference": mean,
                    "ci95": [lo, hi],
                }

    sweep = {}
    for beta in (*cfg.beta_sweep, cfg.dpo_anchored.beta):
        if beta == cfg.dpo_anchored.beta:
            model = models["dpo_nll"]
        else:
            model, _ = train_dpo(
                models["sft_raw"],
                tok,
                prompts,
                chosen,
                rejected,
                DPOConfig(**{**asdict(cfg.dpo_anchored), "beta": beta}),
            )
        replies = generate(model, tok, [r.text for r in ds.test_id])
        reviews = [review(r, x) for r, x in zip(ds.test_id, replies, strict=True)]
        total = float(sequence_logprobs(model, tok, reference_pairs).sum())
        sweep[str(beta)] = {
            "pass_rate": rate([r.passed for r in reviews]),
            "clean_reply_perplexity": perplexity_per_token(total, tokens),
        }
        log(f"beta {beta}: pass {sweep[str(beta)]['pass_rate']:.1%}")

    metrics = {
        "config": {
            "data": {
                "n_train": cfg.n_train,
                "n_test": cfg.n_test,
                "n_para": cfg.n_para,
                "seed": cfg.seed,
                "corrected_pairs": len(flawed),
            },
            "model": model_cfg.to_dict(),
            "parameters": models["sft_raw"].n_params(),
            "sft": asdict(cfg.sft),
            "dpo_plain": asdict(cfg.dpo_plain),
            "dpo_nll": asdict(cfg.dpo_anchored),
            "sample_temperature": cfg.sample_temperature,
        },
        "log_quality": {
            "sent_pass_rate": rate([review(e.report, e.sent).passed for e in ds.train]),
            "flaw_counts": {
                f: sum(f in e.flaws for e in ds.train)
                for f in ("wrong_tier", "missing_safety", "compensation", "rambling", "no_signoff")
            },
        },
        "unknown_word_rate": {
            name: sum(tok.unknown_rate(r.text) for r in reports) / len(reports)
            for name, reports in sets.items()
        },
        "systems": SYSTEMS,
        "results": results,
        "comparisons": comparisons,
        "beta_sweep": sweep,
        "training": {
            name: {
                "seconds": lg.seconds,
                "steps": lg.steps,
                "loss": lg.loss,
                "reward_accuracy": lg.reward_accuracy,
                "margin": lg.margin,
            }
            for name, lg in logs.items()
        },
        "total_seconds": time.perf_counter() - started,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2))
    write_samples(out_dir / "samples.md", ds.test_id, replies_by)
    if artifacts is not None:
        artifacts.mkdir(parents=True, exist_ok=True)
        (artifacts / "tokenizer.json").write_text(tok.to_json())
        (artifacts / "model_config.json").write_text(json.dumps(model_cfg.to_dict()))
        for name, model in models.items():
            torch.save(model.state_dict(), artifacts / f"{name}.pt")
    log(f"done in {metrics['total_seconds']:.0f}s")
    return metrics


def write_samples(
    path: Path,
    reports: list[Report],
    replies_by: dict[tuple[str, str, str], list[str]],
    limit: int = 6,
) -> None:
    """Reports where SFT failed and DPO + NLL passed (greedy), and any where DPO + NLL still fails."""
    lines = ["# Sample replies (greedy decoding, held-out reports)", ""]
    sft = replies_by[("sft_raw", "test_id", "greedy")]
    dpo = replies_by[("dpo_nll", "test_id", "greedy")]
    plain = replies_by[("dpo_plain", "test_id", "greedy")]
    fixed = [
        i
        for i, r in enumerate(reports)
        if not review(r, sft[i]).passed and review(r, dpo[i]).passed
    ]
    still = [i for i, r in enumerate(reports) if not review(r, dpo[i]).passed]
    for title, chosen in (
        ("SFT failed, DPO + NLL fixed it", fixed[:limit]),
        ("DPO + NLL still fails", still[:limit]),
    ):
        lines += [f"## {title}", ""]
        if not chosen:
            lines += ["None.", ""]
        for i in chosen:
            r = reports[i]
            lines += [
                f"**Report** ({r.issue}, {r.month}, {r.tone}; policy: {r.tier}): {r.text}",
                "",
                f"- SFT: {sft[i]}  ",
                f"  review: {'pass' if review(r, sft[i]).passed else '; '.join(review(r, sft[i]).notes)}",
                f"- Plain DPO: {plain[i]}  ",
                f"  review: {'pass' if review(r, plain[i]).passed else '; '.join(review(r, plain[i]).notes)}",
                f"- DPO + NLL: {dpo[i]}  ",
                f"  review: {'pass' if review(r, dpo[i]).passed else '; '.join(review(r, dpo[i]).notes)}",
                "",
            ]
    path.write_text("\n".join(lines))


def load_models(artifacts: Path) -> tuple[Tokenizer, dict[str, TinyGPT]]:
    tok = Tokenizer.from_json((artifacts / "tokenizer.json").read_text())
    cfg = GPTConfig(**json.loads((artifacts / "model_config.json").read_text()))
    models = {}
    for name in ("sft_raw", "sft_corrected", "dpo_plain", "dpo_nll"):
        model = TinyGPT(cfg)
        model.load_state_dict(torch.load(artifacts / f"{name}.pt"))
        model.eval()
        models[name] = model
    return tok, models

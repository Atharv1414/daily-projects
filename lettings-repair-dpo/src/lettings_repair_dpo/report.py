"""Charts from ``reports/metrics.json``. Needs only matplotlib, so charts can be rebuilt without PyTorch."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ORDER = ["rules", "sft_raw", "sft_corrected", "dpo_plain", "dpo_nll"]
LABELS = {
    "rules": "Rules",
    "sft_raw": "SFT (raw log)",
    "sft_corrected": "SFT (corrected log)",
    "dpo_plain": "SFT + plain DPO",
    "dpo_nll": "SFT + DPO + NLL",
}
COLOURS = {
    "rules": "#8a8f98",
    "sft_raw": "#c98a3b",
    "sft_corrected": "#4f7cac",
    "dpo_plain": "#b5534a",
    "dpo_nll": "#2f7d5b",
}
CHECK_LABELS = {
    "tier": "Right priority",
    "safety": "Safety advice",
    "no_promise": "No money promised",
    "well_formed": "Well formed",
}


def _style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e7eb", linewidth=0.8)
    ax.set_axisbelow(True)


def pass_rates(metrics: dict, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
    for ax, (set_name, title) in zip(
        axes,
        [
            ("test_id", "New reports, familiar wording"),
            ("test_para", "Paraphrased reports (unseen wording)"),
        ],
        strict=True,
    ):
        x = range(len(ORDER))
        for offset, decoding, alpha in ((-0.18, "greedy", 1.0), (0.18, "sampled", 0.55)):
            values = [metrics["results"][s][set_name][decoding]["pass_rate"] * 100 for s in ORDER]
            lows = [
                v - metrics["results"][s][set_name][decoding]["pass_ci"][0] * 100
                for s, v in zip(ORDER, values, strict=True)
            ]
            highs = [
                metrics["results"][s][set_name][decoding]["pass_ci"][1] * 100 - v
                for s, v in zip(ORDER, values, strict=True)
            ]
            ax.bar(
                [i + offset for i in x],
                values,
                width=0.36,
                color=[COLOURS[s] for s in ORDER],
                alpha=alpha,
                yerr=[lows, highs],
                capsize=2,
                error_kw={"linewidth": 0.8},
                label=decoding,
            )
        ax.set_xticks(list(x), [LABELS[s] for s in ORDER], rotation=25, ha="right", fontsize=9)
        ax.set_title(title, fontsize=11)
        ax.set_ylim(0, 105)
        _style(ax)
    axes[0].set_ylabel("Replies passing every check (%)")
    axes[1].legend(title="Decoding (solid = greedy)", frameon=False, fontsize=9)
    fig.suptitle("Policy pass rate by system, with 95% Wilson intervals", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def checks(metrics: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(10, 4))
    names = list(CHECK_LABELS)
    width = 0.16
    for k, system in enumerate(ORDER):
        values = [metrics["results"][system]["test_id"]["greedy"]["checks"][c] * 100 for c in names]
        ax.bar(
            [i + (k - 2) * width for i in range(len(names))],
            values,
            width=width,
            color=COLOURS[system],
            label=LABELS[system],
        )
    ax.set_xticks(range(len(names)), [CHECK_LABELS[c] for c in names])
    ax.set_ylabel("Replies passing (%)")
    ax.set_ylim(0, 105)
    ax.set_title("Which checks each system passes (familiar wording, greedy)", fontsize=11)
    ax.legend(frameon=False, fontsize=8, ncols=3, loc="lower center")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def dpo_training(metrics: dict, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for name in ("dpo_plain", "dpo_nll"):
        t = metrics["training"][name]
        axes[0].plot(t["steps"], t["margin"], color=COLOURS[name], label=LABELS[name])
        axes[1].plot(t["steps"], t["reward_accuracy"], color=COLOURS[name], label=LABELS[name])
    axes[0].set_title("Implicit reward margin (chosen − rejected)", fontsize=10)
    axes[1].set_title("Pairs ranked correctly in the batch", fontsize=10)
    for ax in axes:
        ax.set_xlabel("Training step")
        _style(ax)
    axes[1].legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def drift(metrics: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    systems = [s for s in ORDER if s != "rules"]
    ppl = [metrics["results"][s]["clean_reply_perplexity"] for s in systems]
    passes = [metrics["results"][s]["test_id"]["greedy"]["pass_rate"] * 100 for s in systems]
    for s, x, y in zip(systems, ppl, passes, strict=True):
        ax.scatter(x, y, s=70, color=COLOURS[s])
        ax.annotate(LABELS[s], (x, y), textcoords="offset points", xytext=(6, 4), fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("Perplexity of a clean, unseen policy reply (log scale, lower = more fluent)")
    ax.set_ylabel("Pass rate (%)")
    ax.set_title("Plain DPO wins its own loss and loses the language", fontsize=10)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def build_all(metrics_path: Path, out_dir: Path) -> list[Path]:
    metrics = json.loads(metrics_path.read_text())
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "pass_rates.png": pass_rates,
        "checks.png": checks,
        "dpo_training.png": dpo_training,
        "drift.png": drift,
    }
    written = []
    for name, fn in paths.items():
        fn(metrics, out_dir / name)
        written.append(out_dir / name)
    return written

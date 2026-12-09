"""Charts for the README, drawn from reports/metrics.json and the training log."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, ACCENT, MUTED, GOOD = "#1f2933", "#2f6fdb", "#9aa5b1", "#2b8a3e"


def _style(ax) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(colors=INK)
    ax.grid(axis="y", color="#e4e7eb", linewidth=0.8)
    ax.set_axisbelow(True)


def write_charts(metrics: dict, artifacts: Path, out: Path) -> list[Path]:
    paths = []

    # 1. Target calls and wall-clock speed per method.
    rows = [r for r in metrics["speed"] if "no cache" not in r["method"]]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    names = [
        r["method"].replace("speculative, ", "spec: ").replace(" (reference)", "") for r in rows
    ]
    axes[0].barh(
        names,
        [r["tokens_per_target_call"] for r in rows],
        color=[MUTED] + [ACCENT] * (len(rows) - 1),
    )
    axes[0].set_xlabel("tokens per target forward pass")
    axes[1].barh(
        names, [r["tokens_per_second"] for r in rows], color=[MUTED] + [ACCENT] * (len(rows) - 1)
    )
    axes[1].set_xlabel("tokens per second (NumPy, laptop CPU)")
    axes[1].set_yticklabels([])
    for ax in axes:
        _style(ax)
        ax.invert_yaxis()
        ax.grid(axis="x", color="#e4e7eb")
    fig.suptitle("Same output, fewer passes of the big model", color=INK, x=0.01, ha="left")
    fig.tight_layout()
    paths.append(out / "speed.png")
    fig.savefig(paths[-1], dpi=110)
    plt.close(fig)

    # 2. Draft length sweep: acceptance falls, tokens per call rises then flattens.
    sweep = metrics["draft_length_sweep"]
    ks = [int(k) for k in sweep]
    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.plot(
        ks,
        [sweep[str(k)]["tokens_per_target_call"] for k in ks],
        marker="o",
        color=ACCENT,
        label="tokens per target call",
    )
    ax2 = ax.twinx()
    ax2.plot(
        ks,
        [sweep[str(k)]["acceptance"] for k in ks],
        marker="s",
        color=GOOD,
        label="draft acceptance rate",
    )
    ax.set_xlabel("draft length k")
    ax.set_ylabel("tokens per target call", color=ACCENT)
    ax2.set_ylabel("acceptance rate", color=GOOD)
    ax2.set_ylim(0, 1)
    _style(ax)
    ax2.spines[["top"]].set_visible(False)
    ax.set_title("Longer drafts: more tokens per call, lower acceptance", color=INK, loc="left")
    fig.tight_layout()
    paths.append(out / "draft_length.png")
    fig.savefig(paths[-1], dpi=110)
    plt.close(fig)

    # 3. Autocomplete quality vs the n-gram baseline.
    typing = metrics["typing"]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    labels = [t["model"] for t in typing]
    x = range(len(labels))
    ax.bar(
        [i - 0.2 for i in x],
        [t["keystroke_savings"] for t in typing],
        width=0.4,
        color=ACCENT,
        label="keystroke savings",
    )
    ax.bar(
        [i + 0.2 for i in x],
        [t["next_word_accuracy"] for t in typing],
        width=0.4,
        color=MUTED,
        label="next-word accuracy",
    )
    ax.set_xticks(list(x), labels)
    ax.set_ylim(0, 1)
    ax.legend(frameon=False, loc="upper right")
    _style(ax)
    ax.set_title("Autocomplete on held-out replies", color=INK, loc="left")
    fig.tight_layout()
    paths.append(out / "autocomplete.png")
    fig.savefig(paths[-1], dpi=110)
    plt.close(fig)

    # 4. Training curves, if the training log is there.
    log = artifacts / "training.json"
    if log.exists():
        data = json.loads(log.read_text())
        fig, ax = plt.subplots(figsize=(6.5, 3.6))
        for (name, d), colour in zip(data.items(), (ACCENT, GOOD), strict=False):
            steps, vals = zip(*d["val_curve"], strict=True)
            ax.plot(steps, vals, color=colour, label=f"{name} ({d['parameters']:,} params)")
        ax.set_xlabel("training step")
        ax.set_ylabel("validation loss (nats/token)")
        ax.legend(frameon=False)
        _style(ax)
        ax.set_title("Both models trained from scratch on CPU", color=INK, loc="left")
        fig.tight_layout()
        paths.append(out / "training.png")
        fig.savefig(paths[-1], dpi=110)
        plt.close(fig)
    return paths

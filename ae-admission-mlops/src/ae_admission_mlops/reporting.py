"""Lifecycle report: a Markdown summary, a JSON record and charts for the README."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .lifecycle import LifecycleResult, summarise  # noqa: E402

INK, MUTED, BLUE, ORANGE, GREY = "#1f2933", "#7b8794", "#2563eb", "#d97706", "#9aa5b1"


def _style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(color="#e4e7eb", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(colors=INK, labelsize=8)


def markdown_table(frame: pd.DataFrame) -> str:
    lines = [
        "| Month | Candidate | Gate | Champion | Live AUROC | Live ECE | Frozen Jan model AUROC "
        "| Baseline AUROC | Drift | Action |",
        "|---|---|---|---|---:|---:|---:|---:|---|---|",
    ]
    for row in frame.itertuples():
        lines.append(
            f"| {row.month} | {row.candidate or '-'} | {row.gate} | {row.champion} "
            f"| {row.live_auroc:.4f} | {row.live_ece:.4f} | {row.frozen_live_auroc:.4f} "
            f"| {row.baseline_live_auroc:.4f} | {row.drift_status} | {row.action} |"
        )
    return "\n".join(lines)


def write_report(result: LifecycleResult, out_dir: Path) -> dict[str, object]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frame = result.as_frame()
    summary = summarise(result)
    (out_dir / "lifecycle.json").write_text(
        json.dumps(
            {"summary": summary, "months": frame.to_dict(orient="records")}, indent=2, default=str
        )
    )
    reasons = "\n".join(f"- **{r.month}** ({r.gate}): {r.gate_reason}" for r in frame.itertuples())
    (out_dir / "lifecycle.md").write_text(
        "# Lifecycle report\n\n"
        + markdown_table(frame)
        + "\n\n## Gate decisions\n\n"
        + reasons
        + "\n\n## Summary\n\n```json\n"
        + json.dumps(summary, indent=2)
        + "\n```\n"
    )
    _chart_performance(frame, out_dir / "live_performance.png")
    _chart_drift(frame, out_dir / "drift_psi.png")
    return summary


def _chart_performance(frame: pd.DataFrame, path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), dpi=110, sharex=True)
    x = list(range(len(frame)))
    for ax in (ax1, ax2):
        _style(ax)
        for i, gate in enumerate(frame["gate"]):
            if gate == "promoted":
                ax.axvline(i, color=BLUE, alpha=0.15, linewidth=6)
    ax1.plot(x, frame["live_auroc"], color=BLUE, marker="o", label="Lifecycle champion")
    ax1.plot(
        x,
        frame["frozen_live_auroc"],
        color=ORANGE,
        marker="s",
        linestyle="--",
        label="January model, never retrained",
    )
    ax1.plot(x, frame["baseline_live_auroc"], color=GREY, marker="^", label="Triage-rule baseline")
    ax1.set_ylabel("Live AUROC", color=INK)
    ax1.legend(frameon=False, fontsize=8, loc="lower left", ncol=3, bbox_to_anchor=(0, 1.0))
    ax2.plot(x, frame["live_ece"], color=BLUE, marker="o")
    ax2.plot(x, frame["frozen_live_ece"], color=ORANGE, marker="s", linestyle="--")
    ax2.axhline(0.03, color=MUTED, linestyle=":", linewidth=1)
    ax2.text(len(frame) - 1, 0.031, "gate limit", fontsize=7, color=MUTED, ha="right")
    ax2.set_ylabel("Live calibration error (ECE)", color=INK)
    ax2.set_xticks(x, frame["month"], rotation=45, ha="right")
    fig.suptitle(
        "Shaded months: a new champion was promoted", x=0.01, ha="left", fontsize=10, color=INK
    )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _chart_drift(frame: pd.DataFrame, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(8, 3.4), dpi=110)
    _style(ax)
    x = list(range(len(frame)))
    colours = [ORANGE if s == "alert" else BLUE for s in frame["drift_status"]]
    ax.bar(x, frame["max_psi"], color=colours)
    ax.plot(x, frame["prediction_psi"], color=INK, marker="o", linewidth=1, label="Prediction PSI")
    ax.axhline(0.10, color=MUTED, linestyle=":", linewidth=1)
    ax.text(0, 0.102, "PSI warn level 0.10", fontsize=7, color=MUTED)
    ax.set_xticks(x, frame["month"], rotation=45, ha="right")
    ax.set_ylabel("Largest feature PSI", color=INK)
    ax.set_title(
        "Feature drift vs the champion's training data (orange = alert raised)",
        loc="left",
        fontsize=10,
        color=INK,
    )
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)

"""Charts and a markdown run report, written to docs/ so they can be committed."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from .evaluate import Scores  # noqa: E402
from .matching import Model  # noqa: E402
from .similarity import FIELDS  # noqa: E402

INK, ACCENT, MUTED, GOOD = "#1f2933", "#2563eb", "#9aa5b1", "#059669"


def _style(ax: plt.Axes, title: str) -> None:
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8)


def weight_histogram(
    con: duckdb.DuckDBPyConnection, path: Path, match: float, review: float
) -> None:
    weights = np.array([w for (w,) in con.execute("select weight from match_edge").fetchall()])
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=120)
    ax.hist(weights, bins=60, color=ACCENT, alpha=0.85)
    ax.axvline(match, color=GOOD, lw=1.5)
    ax.axvline(review, color=MUTED, lw=1.5, ls="--")
    ax.text(match + 0.3, ax.get_ylim()[1] * 0.9, "match", color=GOOD, fontsize=8)
    ax.text(review + 0.3, ax.get_ylim()[1] * 0.9, "review", color=MUTED, fontsize=8)
    ax.set_xlabel("match weight (log2 odds) of stored pairs", fontsize=8)
    _style(ax, "Most pairs are clearly in or clearly out; the review band is narrow")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def field_weights(model: Model, path: Path) -> None:
    weights = model.field_weights()
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=120)
    for f in range(len(FIELDS)):
        w = weights[f]
        ax.scatter([f] * len(w), w, color=[GOOD if v > 0 else "#dc2626" for v in w], s=28, zorder=3)
        ax.plot([f, f], [w.min(), w.max()], color=MUTED, lw=1, zorder=2)
    ax.axhline(0, color=INK, lw=0.6)
    ax.set_xticks(range(len(FIELDS)), FIELDS, rotation=0, fontsize=8)
    ax.set_ylabel("bits of evidence", fontsize=8)
    _style(ax, "What EM learned: evidence per field and agreement level")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def threshold_curve(points: Sequence[tuple[float, Scores]], path: Path, chosen: float) -> None:
    xs = [t for t, _ in points]
    fig, ax = plt.subplots(figsize=(7, 3.2), dpi=120)
    ax.plot(xs, [s.pairwise_precision for _, s in points], color=ACCENT, label="precision")
    ax.plot(xs, [s.pairwise_recall for _, s in points], color=GOOD, label="recall")
    ax.plot(xs, [s.pairwise_f1 for _, s in points], color=INK, ls="--", label="F1")
    ax.axvline(chosen, color=MUTED, lw=1)
    ax.set_xlabel("match threshold (log2 odds)", fontsize=8)
    ax.set_ylim(0.5, 1.01)
    ax.legend(frameon=False, fontsize=8)
    _style(ax, "Pairwise precision and recall against the match threshold")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)

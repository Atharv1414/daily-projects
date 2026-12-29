"""Charts for the report. Written to PNG, small enough to live in the repository."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

PALETTE = {
    "random": "#8a8f98",
    "uncertainty": "#1f6feb",
    "positive": "#d1495b",
    "committee": "#2a9d8f",
    "diversity": "#9b5de5",
    "uncertainty+diversity": "#e09f3e",
}


def _style(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11, loc="left")
    ax.set_xlabel(xlabel, fontsize=9)
    ax.set_ylabel(ylabel, fontsize=9)
    ax.grid(alpha=0.25, linewidth=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(labelsize=8)


def label_efficiency(runs: list[dict[str, Any]], target: float, path: Path) -> Path:
    frame = pd.DataFrame(runs)
    figure, ax = plt.subplots(figsize=(7.2, 4.2), dpi=140)
    for strategy, group in frame.groupby("strategy"):
        mean = group.groupby("labels")["average_precision"].mean()
        ax.plot(
            mean.index,
            mean.to_numpy(),
            label=str(strategy),
            color=PALETTE.get(str(strategy), "#444"),
            linewidth=1.8,
        )
    ax.axhline(target, color="#444", linestyle=":", linewidth=1.0)
    ax.annotate(
        "random sampling at full budget",
        xy=(frame["labels"].max(), target),
        xytext=(-6, 6),
        textcoords="offset points",
        ha="right",
        fontsize=8,
        color="#444",
    )
    _style(
        ax,
        "What a label is worth: average precision against radiographs bought",
        "welds inspected to train on",
        "average precision on the future test set",
    )
    ax.legend(fontsize=8, frameon=False, ncols=2)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def capture_curve(labels: np.ndarray, scores: dict[str, np.ndarray], path: Path) -> Path:
    figure, ax = plt.subplots(figsize=(6.4, 4.2), dpi=140)
    colours = {
        "gradient boosting": "#1f6feb",
        "logistic regression": "#2a9d8f",
        "heat input rule": "#d1495b",
    }
    shares = np.linspace(0.01, 1.0, 100)
    for name, score in scores.items():
        order = np.argsort(-score)
        ordered = labels[order]
        caught = np.cumsum(ordered) / max(labels.sum(), 1)
        positions = (shares * labels.size).astype(int) - 1
        ax.plot(
            shares,
            caught[positions],
            label=name,
            color=colours.get(name, "#444"),
            linewidth=1.8,
        )
    ax.plot(
        shares,
        shares,
        color="#8a8f98",
        linestyle="--",
        linewidth=1.0,
        label="inspect at random",
    )
    _style(
        ax,
        "Defects found for inspection effort spent",
        "share of welds inspected",
        "share of defective welds found",
    )
    ax.legend(fontsize=8, frameon=False, loc="lower right")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def reliability(bins: list[dict[str, float]], path: Path) -> Path:
    figure, ax = plt.subplots(figsize=(5.4, 4.2), dpi=140)
    predicted = [row["mean_predicted"] for row in bins]
    observed = [row["observed_rate"] for row in bins]
    ax.plot(
        [0, max(predicted + observed)],
        [0, max(predicted + observed)],
        color="#8a8f98",
        linestyle="--",
        linewidth=1.0,
    )
    ax.plot(predicted, observed, marker="o", color="#1f6feb", linewidth=1.6, markersize=4)
    _style(
        ax,
        "Does a 10% weld fail one time in ten?",
        "predicted probability (bin mean)",
        "observed defect rate",
    )
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def miss_rate_tradeoff(
    labels: np.ndarray,
    scores: np.ndarray,
    chosen_threshold: float,
    limit: float,
    path: Path,
) -> Path:
    order = np.argsort(-scores)
    ordered_labels = labels[order]
    inspected_share = np.arange(1, labels.size + 1) / labels.size
    found = np.cumsum(ordered_labels) / max(labels.sum(), 1)
    miss = 1.0 - found

    figure, ax = plt.subplots(figsize=(6.4, 4.2), dpi=140)
    ax.plot(inspected_share, miss, color="#1f6feb", linewidth=1.8)
    ax.axhline(limit, color="#d1495b", linestyle="--", linewidth=1.1)
    chosen_share = float((scores >= chosen_threshold).mean())
    chosen_miss = float(
        ((labels.astype(bool)) & (scores < chosen_threshold)).sum() / max(labels.sum(), 1)
    )
    ax.scatter([chosen_share], [chosen_miss], color="#d1495b", zorder=5, s=36)
    ax.annotate(
        f"risk-controlled: {chosen_share:.0%} inspected, {chosen_miss:.1%} missed",
        xy=(chosen_share, chosen_miss),
        xytext=(14, 14),
        textcoords="offset points",
        fontsize=8,
        color="#d1495b",
    )
    ax.annotate(
        f"limit {limit:.0%}",
        xy=(0.82, limit),
        xytext=(0, 5),
        textcoords="offset points",
        fontsize=8,
        color="#d1495b",
    )
    _style(
        ax,
        "How much inspection a promise costs",
        "share of welds inspected",
        "share of defective welds missed",
    )
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def drift_over_time(frame: pd.DataFrame, change_month: int, path: Path) -> Path:
    monthly = frame.groupby("month_index").agg(
        defect_rate=("is_defective", "mean"),
        heat_input=("heat_input_kj_mm", "mean"),
    )
    figure, ax = plt.subplots(figsize=(6.8, 4.0), dpi=140)
    ax.plot(
        monthly.index, monthly["defect_rate"], color="#1f6feb", linewidth=1.8, label="defect rate"
    )
    ax.axvline(change_month - 0.5, color="#d1495b", linestyle="--", linewidth=1.2)
    ax.annotate(
        "new wire supplier",
        xy=(change_month - 0.5, monthly["defect_rate"].max()),
        xytext=(6, -8),
        textcoords="offset points",
        fontsize=8,
        color="#d1495b",
    )
    _style(ax, "The month the process changed", "month of the log", "share of welds defective")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def group_miss_rates(groups: list[dict[str, Any]], limit: float, path: Path) -> Path:
    names = [row["band"] for row in groups]
    marginal = [row["marginal_miss_rate"] for row in groups]
    mondrian = [row["mondrian_miss_rate"] for row in groups]
    positions = np.arange(len(names))

    figure, ax = plt.subplots(figsize=(6.4, 4.0), dpi=140)
    ax.bar(positions - 0.2, marginal, width=0.4, color="#8a8f98", label="one threshold for all")
    ax.bar(positions + 0.2, mondrian, width=0.4, color="#1f6feb", label="threshold per group")
    ax.axhline(limit, color="#d1495b", linestyle="--", linewidth=1.1)
    ax.set_xticks(positions, names, fontsize=8)
    _style(ax, "Who the average was hiding", "", "share of defective welds missed")
    ax.legend(fontsize=8, frameon=False)
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path

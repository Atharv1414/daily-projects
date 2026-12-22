"""Charts for the README, drawn from saved results."""

from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, GREY = "#257de0", "#f47230", "#a3a3a3"
INK, SOFT = "#191919", "#666666"
plt.rcParams.update(
    {
        "font.size": 10,
        "text.color": INK,
        "axes.edgecolor": "#d5d5d5",
        "axes.labelcolor": SOFT,
        "xtick.color": SOFT,
        "ytick.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "figure.dpi": 150,
        "savefig.bbox": "tight",
    }
)


def _title(axes: plt.Axes, title: str, note: str) -> None:
    axes.set_title(f"{title}\n", loc="left", fontweight="bold", fontsize=11.5)
    axes.text(0, 1.02, note, transform=axes.transAxes, color=SOFT, fontsize=9, va="bottom")


def methods_chart(summary: pd.DataFrame, path: Path) -> None:
    rows = summary[summary["member"]].sort_values("auroc")
    figure, axes = plt.subplots(figsize=(7.4, 3.9))
    for place, row in enumerate(rows.itertuples()):
        colour = BLUE if row.method == "Federated" else GREY
        axes.errorbar(row.auroc, place, xerr=row.auroc_sd, color=colour, fmt="o", ms=8, lw=2)
        axes.annotate(
            f"{row.auroc:.3f}", (row.auroc, place), (0, 9), textcoords="offset points", ha="center"
        )
    axes.set_yticks(range(len(rows)), rows["method"])
    axes.set_ylim(-0.6, len(rows) - 0.3)
    axes.set_xlabel("AUROC, averaged over 12 trusts (0.5 is guessing)")
    axes.grid(axis="x", color="#ededed")
    axes.set_axisbelow(True)
    _title(axes, "Sharing no records costs almost nothing", "Bars: spread over simulated networks")
    figure.savefig(path)
    plt.close(figure)


def gains_chart(gains: pd.DataFrame, path: Path) -> None:
    rows = gains.sort_values("trained_on", ascending=False).reset_index(drop=True)
    figure, axes = plt.subplots(figsize=(7.4, 4.6))
    axes.hlines(rows.index, rows["alone"], rows["federated"], color="#d5d5d5", lw=2, zorder=1)
    axes.scatter(rows["alone"], rows.index, s=64, color=ORANGE, label="Training alone", zorder=2)
    axes.scatter(rows["federated"], rows.index, s=64, color=BLUE, label="Federated", zorder=3)
    labels = [f"{r.trust} ({r.trained_on:,})" for r in rows.itertuples()]
    axes.set_yticks(rows.index, labels)
    axes.set_xlabel("AUROC on the trust's own latest patients")
    axes.grid(axis="x", color="#ededed")
    axes.set_axisbelow(True)
    axes.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.13), ncols=2)
    _title(axes, "Small trusts gain the most from joining", "Training patients in brackets")
    figure.savefig(path)
    plt.close(figure)


def privacy_chart(summary: pd.DataFrame, path: Path) -> None:
    means = summary[summary["member"]].set_index("method")["auroc"]
    private = {float(m.split()[-1]): v for m, v in means.items() if m.startswith("Private")}
    epsilons = sorted(private)
    figure, axes = plt.subplots(figsize=(7.4, 3.9))
    for name, label in (
        ("Federated", "Federated, no noise"),
        ("Each trust alone", "Each trust alone"),
        ("Points score", "Points score"),
    ):
        axes.axhline(means[name], color=GREY, lw=1.2, ls=(0, (4, 3)))
        axes.annotate(
            label,
            (1.0, means[name]),
            (4, 0),
            xycoords=("axes fraction", "data"),
            textcoords="offset points",
            va="center",
            color=SOFT,
            fontsize=9,
        )
    axes.plot(epsilons, [private[e] for e in epsilons], color=BLUE, lw=2, marker="o", ms=8)
    for epsilon in epsilons:
        axes.annotate(
            f"{private[epsilon]:.3f}",
            (epsilon, private[epsilon]),
            (24, -15),
            textcoords="offset points",
            ha="center",
        )
    axes.set_xscale("log")
    axes.set_xticks(epsilons, [f"{e:g}" for e in epsilons])
    axes.minorticks_off()
    axes.margins(y=0.15)
    axes.set_xlabel("Epsilon (smaller is more private)")
    axes.set_ylabel("AUROC")
    _title(axes, "What privacy costs", "Average over 12 trusts, all patients protected together")
    figure.savefig(path)
    plt.close(figure)


def reconstruction_chart(record: np.ndarray, guesses: dict[str, np.ndarray], path: Path) -> None:
    figure, panels = plt.subplots(1, len(guesses), figsize=(9.6, 3.4), sharex=True, sharey=True)
    for axes, (name, guess) in zip(panels, guesses.items(), strict=True):
        axes.scatter(record, guess, s=40, color=BLUE, edgecolor="white", linewidth=1)
        axes.set_title(name, loc="left", fontsize=10, fontweight="bold")
        axes.set_xlabel("True value (scaled)")
        axes.grid(color="#ededed")
        axes.set_axisbelow(True)
    panels[0].set_ylabel("What the attacker reads")
    figure.suptitle(
        f"One patient's {len(record)} values, as rebuilt by a curious server",
        x=0.07,
        y=1.0,
        ha="left",
    )
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)

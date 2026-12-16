"""The charts in the report. One colour per method, the same in every chart."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.axes import Axes

from .config import BEFORE_YEARS, RECORDING_CHANGE
from .evaluate import ALL, METHODS
from .severity import RecordingStep

INK, MUTED, GRID, SURFACE = "#191919", "#666666", "#e4e4e2", "#ffffff"
BLUE, ORANGE, AQUA, GREY = "#257de0", "#f47230", "#00b894", "#9a9a97"
# Keeps a number readable where it sits on a reference line.
HALO = {"facecolor": SURFACE, "edgecolor": "none", "pad": 1.5}
COLOUR = {
    "before_after": ORANGE,
    "comparison": AQUA,
    "empirical_bayes": BLUE,
    "bayes_untreated_only": GREY,
}
LABEL = {
    "before_after": "Before and after",
    "comparison": "Allowing for the trend",
    "empirical_bayes": "Empirical Bayes",
    "bayes_untreated_only": "Empirical Bayes,\nfitted without treated sites",
}

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.size": 10.5,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "axes.edgecolor": GRID,
        "axes.facecolor": SURFACE,
        "figure.facecolor": SURFACE,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "legend.frameon": False,
    }
)


def title(ax: Axes, text: str, note: str = "") -> None:
    ax.set_title(text, loc="left", fontsize=13, fontweight="bold", pad=26 if note else 10)
    if note:
        ax.text(0, 1.03, note, transform=ax.transAxes, color=MUTED, fontsize=10, va="bottom")


def save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)


def percent(values: pd.Series | float) -> pd.Series | float:
    return (values - 1) * 100


def interval(ax: Axes, y: float, row: pd.Series, colour: str) -> None:
    ax.plot([percent(row["low"]), percent(row["high"])], [y, y], color=colour, lw=2)
    ax.plot(percent(row["ratio"]), y, "o", color=colour, ms=10, mec=SURFACE, mew=2)


def headline(results: pd.DataFrame, placebo: pd.DataFrame, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6), sharey=True, sharex=True)
    real = results[results["scheme"] == ALL]
    panels = (
        (real, f"{int(real['sites'].iloc[0])} sites with a scheme"),
        (placebo, f"{int(placebo['sites'].iloc[0])} sites where nothing was built"),
    )
    for ax, (data, name) in zip(axes, panels, strict=True):
        for y, method in enumerate(reversed(METHODS)):
            row = data[data["method"] == method].iloc[0]
            interval(ax, y, row, COLOUR[method])
            ax.annotate(
                f"{percent(row['ratio']):+.0f}%",
                (percent(row["ratio"]), y),
                xytext=(0, 10),
                textcoords="offset points",
                ha="center",
                fontweight="bold",
                bbox=HALO,
            )
        ax.axvline(0, color=MUTED, lw=1.5, ls=(0, (4, 3)))
        ax.set_yticks(range(len(METHODS)), [LABEL[m] for m in reversed(METHODS)], color=INK)
        ax.set_ylim(-0.5, len(METHODS) - 0.35)
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Change in collisions, %")
        title(ax, name)
    save(fig, path)


def placebo_years(yearly: pd.DataFrame, works_year: int, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.axvspan(works_year - BEFORE_YEARS - 0.5, works_year - 0.5, color=INK, alpha=0.05, lw=0)
    ax.text(
        works_year - BEFORE_YEARS / 2 - 0.5,
        0.15,
        "years used to pick them",
        ha="center",
        color=MUTED,
    )
    for column, colour, name in (
        ("worst", BLUE, "The 60 worst sites in 2016 to 2018"),
        ("rest", GREY, "All other untreated sites"),
    ):
        ax.plot(yearly.index, yearly[column], color=colour, lw=2, marker="o", ms=7, mec=SURFACE)
        ax.annotate(
            name,
            (yearly.index[-1], yearly[column].iloc[-3:].max()),
            xytext=(0, 14),
            textcoords="offset points",
            ha="right",
        )
    ax.set_ylim(0, None)
    ax.set_xticks(yearly.index)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Collisions per site")
    title(ax, "Pick the worst sites, build nothing, and they improve", "Untreated sites only")
    save(fig, path)


def scheme_types(results: pd.DataFrame, path: Path) -> None:
    data = results[results["scheme"] != ALL]
    bayes = data[data["method"] == "empirical_bayes"].sort_values("ratio", ascending=False)
    fig, ax = plt.subplots(figsize=(9.5, 4.6))
    for y, scheme in enumerate(bayes["scheme"]):
        for method, offset in (("before_after", 0.17), ("empirical_bayes", -0.17)):
            row = data[(data["scheme"] == scheme) & (data["method"] == method)].iloc[0]
            interval(ax, y + offset, row, COLOUR[method])
    names = [f"{s}\n{n} sites" for s, n in zip(bayes["scheme"], bayes["sites"], strict=True)]
    ax.set_yticks(range(len(names)), names, color=INK)
    ax.axvline(0, color=MUTED, lw=1.5, ls=(0, (4, 3)))
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Change in collisions, % (bars show 95% intervals)")
    for method in ("before_after", "empirical_bayes"):
        ax.plot([], [], "o-", color=COLOUR[method], lw=2, ms=8, label=LABEL[method])
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.16), ncols=2)
    clear = int((bayes["high"] < 1).sum())
    title(ax, f"{clear} of {len(bayes)} types show a clear fall in collisions")
    save(fig, path)


def value(money: pd.DataFrame, path: Path) -> None:
    table = money.pivot(index="scheme", columns="method", values="net_benefit") / 1e6
    table = table.sort_values("empirical_bayes")
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    height = 0.34
    for method, offset in (("before_after", 0.19), ("empirical_bayes", -0.19)):
        y = np.arange(len(table)) + offset
        ax.barh(y, table[method], height=height, color=COLOUR[method], label=LABEL[method])
        for at, amount in zip(y, table[method], strict=True):
            sign = "-" if amount < 0 else ""
            ax.annotate(
                f"{sign}£{abs(amount):.0f}m",
                (amount, at),
                xytext=(5 if amount >= 0 else -5, 0),
                textcoords="offset points",
                ha="left" if amount >= 0 else "right",
                va="center",
            )
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(range(len(table)), table.index, color=INK)
    ax.margins(x=0.12)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Benefit minus cost over ten years, £ million")
    ax.legend(loc="lower right")
    title(ax, "Before-and-after figures overstate what every scheme was worth")
    save(fig, path)


def severity(shares: pd.Series, step: RecordingStep, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(9, 4))
    ax.plot(shares.index, shares * 100, color=BLUE, lw=2, marker="o", ms=7, mec=SURFACE)
    ax.axvline(RECORDING_CHANGE - 0.5, color=MUTED, lw=1.5, ls=(0, (4, 3)))
    ax.text(RECORDING_CHANGE - 0.4, 2, "new recording system", color=MUTED)
    first, last = shares.index[0], shares.index[-1]
    for start, end, level in (
        (first, RECORDING_CHANGE - 1, step.share_before),
        (RECORDING_CHANGE, last, step.share_after),
    ):
        ax.plot([start, end], [level * 100] * 2, color=GREY, lw=1.5)
        ax.text((start + end) / 2, level * 100 + 2.2, f"{level:.1%}", ha="center")
    ax.set_ylim(0, 30)
    ax.set_xticks(shares.index)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("% of collisions")
    title(
        ax,
        "Serious injuries rose on paper when the forms changed",
        "Share of collisions recorded as fatal or serious, untreated sites",
    )
    save(fig, path)


def what_next(ranked: pd.DataFrame, path: Path) -> None:
    trend = ranked["later"].sum() / ranked["recent"].sum()
    group = ranked["recent"].clip(upper=12)
    mean = ranked.groupby(group)[["recent", "bayes", "later"]].mean()
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    x = mean["recent"]
    ax.plot(x, x * trend, color=ORANGE, lw=2, label="If the record simply carried on")
    ax.plot(x, mean["bayes"] * trend, color=BLUE, lw=2, label="Empirical Bayes forecast")
    ax.plot(x, mean["later"], "o", color=INK, ms=8, mec=SURFACE, label="What happened")
    ax.set_xlabel("Collisions in 2020 to 2022 (12 or more grouped together)")
    ax.set_ylabel("Collisions in 2023 to 2025")
    ax.set_xlim(0, None)
    ax.set_ylim(0, None)
    ax.legend(loc="upper left")
    title(ax, "A bad record is a warning, not a forecast", "Average site, untreated sites only")
    save(fig, path)


def validation(runs: pd.DataFrame, path: Path) -> None:
    order = ["empirical_bayes", "bayes_untreated_only", "comparison", "before_after"]
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    rng = np.random.default_rng(0)
    for y, method in enumerate(order):
        error = runs.loc[runs["method"] == method, ["ratio", "truth"]]
        points = (error["ratio"] - error["truth"]) * 100
        jitter = y + rng.uniform(-0.2, 0.2, len(points))
        ax.plot(points, jitter, "o", color=COLOUR[method], ms=4, alpha=0.45, mew=0)
        ax.annotate(
            f"{points.mean():+.1f}",
            (points.mean(), y + 0.24),
            ha="center",
            va="bottom",
            fontweight="bold",
            bbox=HALO,
        )
    ax.axvline(0, color=MUTED, lw=1.5, ls=(0, (4, 3)))
    ax.set_yticks(range(len(order)), [LABEL[m] for m in order], color=INK)
    ax.set_ylim(-0.5, len(order) - 0.3)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Estimate minus the true effect, percentage points")
    worlds = runs["seed"].nunique()
    title(
        ax,
        "Only one method is right on average",
        f"Each dot is one of {worlds} invented counties where the true effect is known",
    )
    save(fig, path)

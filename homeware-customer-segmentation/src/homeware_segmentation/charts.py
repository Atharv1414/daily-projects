"""Static PNG charts for the findings report (headless matplotlib)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

BLUE = "#257de0"
ORANGE = "#f47230"
INK = "#191919"
MUTED = "#666666"
GRID = "#e6e6e6"
BLUES = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]


def _style(ax: plt.Axes) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.title.set_color(INK)


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def segment_shares(summary: pd.DataFrame, path: Path) -> Path:
    """Share of customers vs share of revenue for each RFM segment."""
    fig, ax = plt.subplots(figsize=(9, 5.2))
    y = np.arange(len(summary))
    h = 0.38
    ax.barh(y - h / 2, summary["customer_share"] * 100, h - 0.04, color=BLUE, label="Share of customers")
    ax.barh(y + h / 2, summary["revenue_share"] * 100, h - 0.04, color=ORANGE, label="Share of revenue")
    for yi, v in zip(y, summary["revenue_share"] * 100, strict=True):
        label = f"{v:.1f}%" if v < 1 else f"{v:.0f}%"
        ax.text(v + 0.4, yi + h / 2, label, va="center", fontsize=8, color=INK)
    ax.set_yticks(y, summary.index)
    ax.invert_yaxis()
    ax.set_xlabel("% of total", color=MUTED)
    ax.set_title("Customers vs revenue by RFM segment", loc="left", fontsize=12, fontweight="bold")
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    _style(ax)
    return _save(fig, path)


def rf_heatmap(scored: pd.DataFrame, path: Path) -> Path:
    """Average net revenue per customer across the R x F score grid."""
    grid = scored.pivot_table(index="f_score", columns="r_score", values="monetary", aggfunc="mean")
    grid = grid.reindex(index=[5, 4, 3, 2, 1], columns=[1, 2, 3, 4, 5])
    counts = scored.pivot_table(index="f_score", columns="r_score", values="monetary", aggfunc="size")
    counts = counts.reindex(index=[5, 4, 3, 2, 1], columns=[1, 2, 3, 4, 5]).fillna(0)
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("blues", BLUES)
    fig, ax = plt.subplots(figsize=(7, 5.4))
    im = ax.imshow(grid.to_numpy(dtype=float), cmap=cmap, aspect="auto")
    vmax = np.nanmax(grid.to_numpy(dtype=float))
    for i in range(5):
        for j in range(5):
            val = grid.iat[i, j]
            if np.isnan(val):
                continue
            colour = "white" if val > vmax * 0.55 else INK
            ax.text(j, i - 0.1, f"£{val:,.0f}", ha="center", va="center", fontsize=9, color=colour)
            ax.text(
                j, i + 0.22, f"n={int(counts.iat[i, j])}", ha="center", va="center", fontsize=7, color=colour
            )
    ax.set_xticks(range(5), [f"R{r}" for r in grid.columns])
    ax.set_yticks(range(5), [f"F{f}" for f in grid.index])
    ax.set_xlabel("Recency score (5 = bought most recently)", color=MUTED)
    ax.set_ylabel("Frequency score (5 = most orders)", color=MUTED)
    ax.set_title(
        "Average net revenue per customer by R x F score", loc="left", fontsize=12, fontweight="bold"
    )
    cbar = fig.colorbar(im, ax=ax, fraction=0.04)
    cbar.ax.tick_params(labelsize=8, colors=MUTED)
    cbar.outline.set_visible(False)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    return _save(fig, path)


def holdout_repurchase(holdout: pd.DataFrame, path: Path) -> Path:
    """Repurchase rate in the hold-out window by segment, against the base rate."""
    base = holdout.attrs.get("base_rate", float("nan"))
    fig, ax = plt.subplots(figsize=(9, 5))
    y = np.arange(len(holdout))
    ax.barh(y, holdout["repurchase_rate"] * 100, 0.6, color=BLUE)
    for yi, rate, lift in zip(y, holdout["repurchase_rate"] * 100, holdout["lift"], strict=True):
        ax.text(
            rate + 0.6,
            yi,
            f"{rate:.0f}%  ({lift:.1f}x)",
            va="center",
            fontsize=8,
            color=INK,
            zorder=4,
            bbox={"facecolor": "white", "edgecolor": "none", "pad": 1},
        )
    ax.axvline(base * 100, color=MUTED, linestyle="--", linewidth=1.2, zorder=1)
    ax.text(base * 100 + 0.5, len(holdout) - 0.4, f"all customers {base:.0%}", fontsize=8, color=MUTED)
    ax.set_yticks(y, holdout.index)
    ax.invert_yaxis()
    ax.set_xlabel(
        f"% who ordered again in the next {holdout.attrs.get('horizon_days', 90)} days", color=MUTED
    )
    ax.set_title(
        f"Hold-out test: segments built at {holdout.attrs.get('cutoff', '')} predict who buys next",
        loc="left",
        fontsize=12,
        fontweight="bold",
    )
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)
    return _save(fig, path)


def top_rules(rules: pd.DataFrame, path: Path, top_n: int = 12) -> Path:
    """Lift of the strongest significant rules, labelled with confidence."""
    actionable = rules[rules["actionable"]].copy()
    # A -> B and B -> A share one itemset; show only the direction with the higher confidence.
    actionable["itemset"] = [
        frozenset(a.split(" + ")) | {c}
        for a, c in zip(actionable["antecedent"], actionable["consequent"], strict=True)
    ]
    actionable = actionable.sort_values(["lift", "confidence"], ascending=False)
    top = actionable.drop_duplicates("itemset").head(top_n).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    labels = [f"{a}  →  {c}" for a, c in zip(top["antecedent"], top["consequent"], strict=True)]
    y = np.arange(len(top))
    ax.barh(y, top["lift"], 0.6, color=BLUE)
    for yi, lift, conf in zip(y, top["lift"], top["confidence"], strict=True):
        ax.text(lift + 0.15, yi, f"{lift:.1f}x · conf {conf:.0%}", va="center", fontsize=8, color=INK)
    ax.axvline(1, color=MUTED, linestyle="--", linewidth=1)
    ax.set_yticks(y, labels, fontsize=8)
    ax.set_xlabel("Lift (1 = no better than chance)", color=MUTED)
    ax.set_title(
        "Strongest product associations (significant, BH q < 0.05)",
        loc="left",
        fontsize=12,
        fontweight="bold",
    )
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)
    return _save(fig, path)


def lorenz(x: np.ndarray, y: np.ndarray, gini: float, path: Path) -> Path:
    """Cumulative revenue curve with the 20% marker."""
    fig, ax = plt.subplots(figsize=(6.5, 5))
    ax.plot(x * 100, y * 100, color=BLUE, linewidth=2)
    ax.plot([0, 100], [0, 100], color=MUTED, linestyle="--", linewidth=1)
    k = int(round(0.2 * (len(x) - 1)))
    ax.scatter([x[k] * 100], [y[k] * 100], s=50, color=BLUE, edgecolor="white", linewidth=2, zorder=3)
    ax.annotate(
        f"Top 20% of customers\n= {y[k]:.0%} of revenue",
        (x[k] * 100, y[k] * 100),
        xytext=(30, 45),
        fontsize=9,
        color=INK,
        arrowprops={"arrowstyle": "-", "color": MUTED},
    )
    ax.text(70, 64, "equal spend", fontsize=8, color=MUTED, rotation=36)
    ax.set_xlabel("% of customers (highest spenders first)", color=MUTED)
    ax.set_ylabel("% of net revenue", color=MUTED)
    ax.set_title(f"Revenue concentration (Gini {gini:.2f})", loc="left", fontsize=12, fontweight="bold")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 101)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    _style(ax)
    return _save(fig, path)

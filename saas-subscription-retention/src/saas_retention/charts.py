"""Matplotlib charts for the findings report (headless Agg backend)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

COLOURS = {
    "new": "#2a9d8f",
    "expansion": "#8ab17d",
    "reactivation": "#e9c46a",
    "contraction": "#f4a261",
    "churn": "#e76f51",
}
PLAN_COLOURS = {"Starter": "#e76f51", "Growth": "#2a9d8f", "Enterprise": "#264653"}


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def mrr_waterfall(movements: pd.DataFrame, path: Path) -> Path:
    """Stacked monthly MRR gains (up) and losses (down) with closing MRR on a second axis."""
    fig, ax = plt.subplots(figsize=(11, 4.8))
    x = np.arange(len(movements))
    labels = [m.strftime("%b %y") for m in movements.index]
    bottom = np.zeros(len(movements))
    for col in ("new", "expansion", "reactivation"):
        ax.bar(x, movements[col] / 1000, bottom=bottom, color=COLOURS[col], label=col.title())
        bottom += movements[col] / 1000
    bottom = np.zeros(len(movements))
    for col in ("contraction", "churn"):
        ax.bar(x, -movements[col] / 1000, bottom=bottom, color=COLOURS[col], label=col.title())
        bottom -= movements[col] / 1000
    ax.axhline(0, color="#333", lw=0.8)
    ax.set_ylabel("MRR movement (£k)")
    ax.set_xticks(x, labels, rotation=45, ha="right", fontsize=8)
    ax2 = ax.twinx()
    ax2.plot(x, movements["closing"] / 1000, color="#264653", marker="o", ms=3, label="Closing MRR")
    ax2.set_ylabel("Closing MRR (£k)")
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8, ncol=3, frameon=False)
    ax.set_title("Monthly MRR movements", loc="left", fontweight="bold")
    return _save(fig, path)


def cohort_heatmap(matrix: pd.DataFrame, path: Path, max_age: int = 12) -> Path:
    """Logo-retention heatmap by signup cohort."""
    data = matrix.loc[:, matrix.columns <= max_age]
    fig, ax = plt.subplots(figsize=(10, 7))
    im = ax.imshow(data.values, cmap="YlGnBu", vmin=0.3, vmax=1.0, aspect="auto")
    ax.set_xticks(range(data.shape[1]), data.columns)
    ax.set_yticks(range(data.shape[0]), data.index, fontsize=8)
    for (i, j), v in np.ndenumerate(data.values):
        if not np.isnan(v):
            ax.text(
                j, i, f"{v:.0%}", ha="center", va="center", fontsize=6, color="white" if v > 0.75 else "#222"
            )
    ax.set_xlabel("Months since signup")
    ax.set_ylabel("Signup cohort")
    fig.colorbar(im, ax=ax, fraction=0.03, format=matplotlib.ticker.PercentFormatter(1.0))
    ax.set_title("Logo retention by signup cohort", loc="left", fontweight="bold")
    return _save(fig, path)


def survival_curves(curves: dict[str, pd.DataFrame], path: Path) -> Path:
    """Kaplan-Meier step curves with confidence bands, one per group."""
    fig, ax = plt.subplots(figsize=(8, 4.8))
    for name, km in curves.items():
        t = np.r_[0, km.index.values]
        colour = PLAN_COLOURS.get(name)
        ax.step(t, np.r_[1, km["survival"].values], where="post", label=name, color=colour)
        ax.fill_between(
            t,
            np.r_[1, km["ci_low"].values],
            np.r_[1, km["ci_high"].values],
            step="post",
            alpha=0.15,
            color=colour,
        )
    ax.set_ylim(0, 1.02)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Months since signup")
    ax.set_ylabel("Share of accounts still subscribed")
    ax.legend(frameon=False)
    ax.grid(alpha=0.3)
    ax.set_title("Kaplan-Meier survival by plan", loc="left", fontweight="bold")
    return _save(fig, path)


def churn_drivers(segments: dict[str, pd.DataFrame], path: Path) -> Path:
    """Horizontal bars of monthly churn rate with 95% CIs for each driver."""
    rows = []
    for driver, table in segments.items():
        for level, r in table.iterrows():
            rows.append((f"{driver}: {level}", r["monthly_churn"], r["ci_low"], r["ci_high"]))
    rows.sort(key=lambda r: r[1])
    fig, ax = plt.subplots(figsize=(8, 0.35 * len(rows) + 1))
    y = np.arange(len(rows))
    rates = np.array([r[1] for r in rows])
    err = np.array([[r[1] - r[2] for r in rows], [r[3] - r[1] for r in rows]])
    ax.barh(y, rates, xerr=err, color="#2a9d8f", ecolor="#555", capsize=2)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=8)
    ax.xaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    ax.set_xlabel("Monthly logo churn rate (95% CI)")
    ax.set_title("Churn drivers", loc="left", fontweight="bold")
    return _save(fig, path)

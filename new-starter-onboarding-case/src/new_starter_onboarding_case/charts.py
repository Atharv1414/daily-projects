"""Charts for the business case. One palette, labelled axes, no chart junk."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

INK = "#1f2a30"
MUTED = "#6b7780"
NOW = "#c2552d"
FUTURE = "#2f6f8f"
GOOD = "#3c7a3b"


def _style(ax, title: str, xlabel: str = "", ylabel: str = "") -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold")
    ax.set_xlabel(xlabel, color=MUTED)
    ax.set_ylabel(ylabel, color=MUTED)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(colors=MUTED)


def _save(fig, out: Path, name: str) -> str:
    out.mkdir(parents=True, exist_ok=True)
    path = out / name
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return name


def stage_waits(stages: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    s = stages.sort_values("case_days_total")
    ax.barh(s["stage"], s["case_days_total"] / 1000, color=NOW)
    for y, (m, p, total) in enumerate(
        zip(s["median_days"], s["p90_days"], s["case_days_total"] / 1000, strict=True)
    ):
        ax.text(
            total + 0.3, y, f"median {m:.1f} d · p90 {p:.1f} d", va="center", color=INK, fontsize=8
        )
    ax.set_xlim(0, s["case_days_total"].max() / 1000 * 1.45)
    _style(ax, "Where the waiting goes (all cases, thousands of case-days)", "thousand case-days")
    return _save(fig, out, "stage_waits.png")


def days_to_start(cases: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    started = cases[cases["status"] == "started"]
    roles = started.groupby("role")["days_to_start"].median().sort_values().index
    data = [started.loc[started["role"] == r, "days_to_start"] for r in roles]
    ax.boxplot(
        data,
        vert=False,
        tick_labels=roles,
        showfliers=False,
        medianprops={"color": NOW, "linewidth": 2},
    )
    ax.axvline(14, color=GOOD, linestyle="--")
    ax.text(14.3, len(roles) + 0.3, "14-day standard", color=GOOD, fontsize=9)
    _style(ax, "Offer accepted to first day, by role", "days")
    return _save(fig, out, "days_to_start.png")


def withdrawal_hazard(hazard: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    h = hazard[hazard["at_risk"] >= 50]
    ax.bar(h["week"], h["hazard"] * 100, color=NOW)
    for x, (v, n) in enumerate(
        zip(h["hazard"], h["at_risk"], strict=True), start=int(h["week"].min())
    ):
        ax.text(x, v * 100 + 0.2, f"{n:,} waiting", ha="center", fontsize=8, color=MUTED)
    _style(
        ax, "Chance a waiting candidate withdraws that week", "week since offer", "% withdrawing"
    )
    return _save(fig, out, "withdrawal_hazard.png")


def attrition(comparison, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(6, 4))
    vals = [comparison.ready_rate * 100, comparison.not_ready_rate * 100]
    ax.bar(["Ready on day one", "Not ready"], vals, color=[GOOD, NOW])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.6, f"{v:.1f}%", ha="center", color=INK)
    _style(ax, "Left within 90 days", ylabel="% of starters")
    return _save(fig, out, "attrition_by_readiness.png")


def simulation(current, future, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    bins = np.arange(10, 60, 1)
    ax.hist([r.days_to_start for r in current], bins=bins, alpha=0.75, color=NOW, label="Current")
    ax.hist([r.days_to_start for r in future], bins=bins, alpha=0.75, color=FUTURE, label="Future")
    ax.axvline(14, color=GOOD, linestyle="--")
    ax.legend(frameon=False)
    _style(ax, "Simulated days to start, one year of hires", "days", "hires")
    return _save(fig, out, "simulation.png")


def tornado(t: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    t = t.iloc[::-1]
    ax.barh(t["driver"], t["low"] / 1000, color=NOW)
    ax.barh(t["driver"], t["high"] / 1000, color=FUTURE)
    ax.axvline(0, color=INK)
    _style(ax, "NPV sensitivity to ±25% in each driver", "change in NPV, £ thousand")
    return _save(fig, out, "tornado.png")


def monte_carlo(npvs: np.ndarray, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(npvs / 1000, bins=50, color=FUTURE)
    ax.axvline(0, color=NOW)
    _style(ax, "Five-year NPV across 5,000 draws of the uncertain inputs", "£ thousand", "draws")
    return _save(fig, out, "monte_carlo.png")


def cumulative(flows: pd.DataFrame, out: Path) -> str:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(flows["year"], flows["cumulative"] / 1000, marker="o", color=FUTURE)
    ax.axhline(0, color=MUTED)
    _style(ax, "Cumulative net cash, base case", "year", "£ thousand")
    return _save(fig, out, "cumulative_cash.png")

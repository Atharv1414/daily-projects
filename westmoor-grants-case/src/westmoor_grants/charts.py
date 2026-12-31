"""The six charts the paper needs. Matplotlib only, no styling packages."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

INK = "#1d2a33"
ACCENT = "#2f6650"
WARN = "#a8572a"
MUTED = "#8aa0ab"


def _finish(fig, axes, title: str, subtitle: str = "") -> None:
    axes.set_title(title, loc="left", fontsize=13, color=INK, pad=26 if subtitle else 8)
    if subtitle:
        axes.text(
            0, 1.012, subtitle, transform=axes.transAxes, fontsize=9.5, color=MUTED, va="bottom"
        )
    for side in ("top", "right"):
        axes.spines[side].set_visible(False)
    axes.spines["left"].set_color(MUTED)
    axes.spines["bottom"].set_color(MUTED)
    axes.tick_params(colors=MUTED, labelsize=9)
    fig.tight_layout()


def win_rate_by_funder(frame: pd.DataFrame, path: Path) -> Path:
    live = frame[frame["withdrawn"] == 0]
    grouped = (
        live.groupby("funder")
        .agg(bids=("won", "size"), won=("won", "sum"), awarded=("awarded", "sum"))
        .assign(rate=lambda data: data["won"] / data["bids"])
        .sort_values("rate")
    )
    fig, axes = plt.subplots(figsize=(8, 4.5))
    axes.barh(grouped.index, grouped["rate"], color=ACCENT)
    for name, row in grouped.iterrows():
        axes.text(
            row["rate"] + 0.005,
            name,
            f"{row['rate']:.0%}  ({int(row['bids'])} bids)",
            va="center",
            fontsize=8.5,
            color=INK,
        )
    axes.set_xlim(0, grouped["rate"].max() * 1.35)
    axes.set_xlabel("win rate")
    _finish(fig, axes, "Win rate by funder", "Four years of bids, withdrawals excluded")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def officer_days_wasted(frame: pd.DataFrame, path: Path) -> Path:
    live = frame[frame["withdrawn"] == 0].copy()
    live["year"] = live["financial_year"]
    grouped = live.groupby(["year", "won"])["officer_days"].sum().unstack(fill_value=0)
    fig, axes = plt.subplots(figsize=(8, 4.2))
    axes.bar(grouped.index, grouped.get(1, 0), label="bids that were won", color=ACCENT)
    axes.bar(
        grouped.index,
        grouped.get(0, 0),
        bottom=grouped.get(1, 0),
        label="bids that were lost",
        color=WARN,
    )
    axes.set_ylabel("officer days")
    axes.legend(frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(0, -0.08), ncols=2)
    _finish(
        fig,
        axes,
        "Where the fundraising team's time goes",
        "Writing a bid costs the same whether or not it lands",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def model_calibration(calibration: list[dict], auc: float, path: Path) -> Path:
    fig, axes = plt.subplots(figsize=(6.2, 5))
    predicted = [row["predicted"] for row in calibration]
    observed = [row["observed"] for row in calibration]
    limit = max(predicted + observed) * 1.2
    axes.plot([0, limit], [0, limit], color=MUTED, linestyle="--", linewidth=1)
    axes.scatter(
        predicted, observed, s=[row["bids"] for row in calibration], color=ACCENT, alpha=0.8
    )
    for row in calibration:
        axes.annotate(
            f"bin {row['bin']}",
            (row["predicted"], row["observed"]),
            textcoords="offset points",
            xytext=(8, -3),
            fontsize=8.5,
            color=INK,
        )
    axes.set_xlabel("predicted win rate")
    axes.set_ylabel("observed win rate")
    axes.set_xlim(0, limit)
    axes.set_ylim(0, limit)
    _finish(
        fig,
        axes,
        "Is the model honest about its own confidence?",
        f"Held-out year, AUC {auc:.2f}; points on the line are well calibrated",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def recovery_by_strategy(results: dict, path: Path) -> Path:
    names = list(results)
    claimed = [results[name].total_claimed for name in names]
    unclaimed = [results[name].unclaimed_costs for name in names]
    fig, axes = plt.subplots(figsize=(8.4, 4.4))
    positions = np.arange(len(names))
    axes.bar(
        positions - 0.19,
        [value / 1e6 for value in claimed],
        0.38,
        label="claimed from grants",
        color=ACCENT,
    )
    axes.bar(
        positions + 0.19,
        [value / 1e6 for value in unclaimed],
        0.38,
        label="left on reserves",
        color=WARN,
    )
    axes.set_xticks(positions)
    axes.set_xticklabels(names, fontsize=9)
    axes.set_ylabel("£m over four years")
    axes.set_ylim(0, max(claimed) / 1e6 * 1.22)
    axes.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncols=2)
    for index, value in enumerate(claimed):
        axes.text(
            index - 0.19,
            value / 1e6 + 0.03,
            f"£{value / 1e6:.2f}m",
            ha="center",
            fontsize=9,
            color=INK,
        )
    _finish(
        fig,
        axes,
        "How much of the charity's spending the grants actually cover",
        "Same ledger, same grants, three ways of deciding what to claim where",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def option_npv(appraisals: list, path: Path) -> Path:
    names = [appraisal.option for appraisal in appraisals]
    values = [appraisal.npv / 1000 for appraisal in appraisals]
    colours = [ACCENT if value >= 0 else WARN for value in values]
    fig, axes = plt.subplots(figsize=(8.4, 4.4))
    axes.bar(names, values, color=colours)
    axes.axhline(0, color=MUTED, linewidth=1)
    for index, value in enumerate(values):
        axes.text(
            index,
            value + (3 if value >= 0 else -9),
            f"£{value:,.0f}k",
            ha="center",
            fontsize=9.5,
            color=INK,
        )
    axes.set_ylabel("five-year NPV, £000")
    axes.tick_params(axis="x", labelsize=8.5)
    _finish(fig, axes, "Net present value of each option", "3.5% real discount rate (Green Book)")
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def tornado_chart(rows: list[dict], path: Path) -> Path:
    labels = [row["driver"].replace("_", " ") for row in rows]
    base = rows[0]["base"] if rows else 0
    fig, axes = plt.subplots(figsize=(8, 4.4))
    for index, row in enumerate(rows):
        low = (row["low"] - base) / 1000
        high = (row["high"] - base) / 1000
        axes.barh(index, high - low, left=min(low, high), color=ACCENT if high >= low else WARN)
    axes.set_yticks(range(len(labels)))
    axes.set_yticklabels(labels, fontsize=9)
    axes.axvline(0, color=MUTED, linewidth=1)
    axes.set_xlabel("change in NPV, £000, each driver ±30%")
    _finish(
        fig,
        axes,
        "Which assumption would change the recommendation",
        f"Around a base NPV of £{base / 1000:,.0f}k",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def monte_carlo_chart(samples: np.ndarray, path: Path) -> Path:
    fig, axes = plt.subplots(figsize=(8, 4.4))
    axes.hist(samples / 1000, bins=60, color=ACCENT, alpha=0.85)
    axes.axvline(0, color=WARN, linewidth=1.5)
    axes.axvline(np.percentile(samples, 10) / 1000, color=INK, linestyle="--", linewidth=1)
    axes.axvline(np.percentile(samples, 90) / 1000, color=INK, linestyle="--", linewidth=1)
    axes.set_xlabel("five-year NPV, £000")
    axes.set_ylabel("runs")
    _finish(
        fig,
        axes,
        "The recommended option, with the optimism taken out",
        "10,000 runs; dashed lines are the 10th and 90th percentiles",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def expiring_funding(grants, results, ledger_end, path: Path) -> Path:
    """How much of each year's awards went back unspent, rule by rule.

    Only grants that closed inside the ledger are counted. A grant that runs past the
    last month of data is not unspent — the charity simply has not spent it yet, and
    counting it would flatter whichever rule happened to leave it alone.
    """
    rows = []
    closed = [grant for grant in grants if grant.ends <= ledger_end]
    for name, result in results.items():
        by_year: dict[str, float] = {}
        for grant in closed:
            start = grant.ends.year if grant.ends.month >= 4 else grant.ends.year - 1
            year = f"{start}/{str(start + 1)[-2:]}"
            unspent = max(0.0, grant.awarded - result.claimed_for(grant.id))
            by_year[year] = by_year.get(year, 0.0) + unspent
        for year, value in by_year.items():
            rows.append({"strategy": name, "year": year, "unspent": value / 1000})
    frame = (
        pd.DataFrame(rows).pivot(index="year", columns="strategy", values="unspent").sort_index()
    )

    fig, axes = plt.subplots(figsize=(8.4, 4.4))
    frame.plot(kind="bar", ax=axes, color=[WARN, MUTED, ACCENT], width=0.8)
    axes.set_ylabel("£000 awarded but unclaimed")
    axes.set_xlabel("")
    axes.legend(frameon=False, fontsize=9, loc="upper left", bbox_to_anchor=(0, -0.08), ncols=3)
    axes.tick_params(axis="x", rotation=0)
    _finish(
        fig,
        axes,
        "Money handed back to funders, by the year the grant closed",
        f"Grants that closed on or before {ledger_end:%B %Y}; later grants are still live",
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path

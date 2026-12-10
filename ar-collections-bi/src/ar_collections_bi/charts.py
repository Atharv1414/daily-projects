"""Static PNG charts for reports and the README, rendered headless with matplotlib."""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.dates import DateFormatter, MonthLocator  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

from .metrics import KPI_BY_KEY, monthly  # noqa: E402

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
#: Sequential blue ramp for ageing buckets, Current (lightest) to 90+ (darkest).
AGEING_RAMP = ["#84b9f3", "#519ced", "#2370cd", "#1757ac", "#0e3d7e"]
SEGMENT_ORDER = ["Housebuilder", "Contractor", "Retailer", "Public Sector"]


def _style(ax: plt.Axes, title: str, subtitle: str) -> None:
    ax.set_title(f"{title}\n", loc="left", fontsize=12.5, color=INK, fontweight="bold")
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9, color=INK_2, va="bottom")
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.tick_params(colors=INK_2, labelsize=8.5, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig: plt.Figure, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)
    return path


def dso_trend(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """DSO against best possible DSO, with the delinquency gap shaded and the target marked."""
    df = monthly(con)
    x = pd.to_datetime(df["month_end"])
    target = KPI_BY_KEY["dso_days"].target
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    ax.fill_between(x, df["best_possible_dso_days"], df["dso_days"], color="#cce3fd", label="Days delinquent")
    ax.plot(x, df["dso_days"], color=SERIES[0], linewidth=2, label="DSO")
    ax.plot(x, df["best_possible_dso_days"], color=INK_2, linewidth=1.5, linestyle=(0, (4, 2)))
    ax.axhline(target, color="#dc3c3d", linewidth=1, linestyle=":")
    ax.text(x.iloc[0], target + 0.6, f"Target {target:g} days", color=INK_2, fontsize=8.5)
    last = df.iloc[-1]
    ax.annotate(
        f"DSO {last['dso_days']:.1f}",
        (x.iloc[-1], last["dso_days"]),
        xytext=(6, 0),
        textcoords="offset points",
        fontsize=9,
        color=INK,
        va="center",
    )
    ax.annotate(
        f"Best possible {last['best_possible_dso_days']:.1f}",
        (x.iloc[-1], last["best_possible_dso_days"]),
        xytext=(6, 0),
        textcoords="offset points",
        fontsize=9,
        color=INK_2,
        va="center",
    )
    ax.set_ylim(35, max(df["dso_days"].max() + 6, target + 6))
    ax.set_ylabel("Days", color=INK_2, fontsize=9)
    ax.set_xlim(x.iloc[0] - pd.Timedelta(days=10), x.iloc[-1] + pd.Timedelta(days=90))
    ax.xaxis.set_major_locator(MonthLocator(bymonth=[1, 4, 7, 10]))
    ax.xaxis.set_major_formatter(DateFormatter("%b %Y"))
    _style(
        ax,
        "Days sales outstanding, monthly",
        "3-month DSO vs best possible DSO (not-yet-due AR only); shaded gap = average days delinquent",
    )
    ax.legend(loc="lower left", frameon=False, fontsize=8.5, labelcolor=INK_2)
    return _save(fig, path)


def ageing_profile(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Stacked month-end AR by ageing bucket."""
    df = con.execute(
        "SELECT month_end, bucket_key, bucket_label, balance FROM v_ageing_monthly "
        "WHERE dimension = 'All' ORDER BY month_end, bucket_key"
    ).df()
    wide = df.pivot(index="month_end", columns="bucket_label", values="balance").fillna(0) / 1e6
    labels = df.drop_duplicates("bucket_key").sort_values("bucket_key")["bucket_label"].tolist()
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    bottom = None
    xs = [pd.Timestamp(d).strftime("%b\n%y") for d in wide.index]
    for colour, label in zip(AGEING_RAMP, labels, strict=True):
        ax.bar(
            xs,
            wide[label],
            bottom=bottom,
            color=colour,
            width=0.72,
            label=label,
            edgecolor="white",
            linewidth=0.8,
        )
        bottom = wide[label] if bottom is None else bottom + wide[label]
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"£{v:.0f}m"))
    ax.tick_params(axis="x", labelsize=7.5)
    _style(ax, "Accounts receivable by ageing bucket, month end", "Days past due date; £m")
    ax.legend(
        ncols=5, loc="upper left", bbox_to_anchor=(0, -0.13), frameon=False, fontsize=8.5, labelcolor=INK_2
    )
    return _save(fig, path)


def segment_lateness(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Value-weighted days late by customer segment and settlement quarter."""
    df = con.execute("SELECT * FROM v_payment_behaviour ORDER BY settled_quarter").df()
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    for colour, seg in zip(SERIES, SEGMENT_ORDER, strict=True):
        part = df[df["segment"] == seg]
        x = pd.to_datetime(part["settled_quarter"])
        ax.plot(x, part["weighted_days_late"], color=colour, linewidth=2, marker="o", markersize=4)
        ax.annotate(
            f"{seg} {part['weighted_days_late'].iloc[-1]:.0f}",
            (x.iloc[-1], part["weighted_days_late"].iloc[-1]),
            xytext=(8, 0),
            textcoords="offset points",
            fontsize=9,
            color=INK,
            va="center",
        )
    ax.set_xticks(pd.to_datetime(df["settled_quarter"].unique()))
    ax.set_xticklabels([f"Q{t.quarter} {t.year}" for t in pd.to_datetime(df["settled_quarter"].unique())])
    ax.set_xlim(right=pd.to_datetime(df["settled_quarter"]).max() + pd.Timedelta(days=150))
    ax.set_ylim(0, df["weighted_days_late"].max() + 5)
    ax.set_ylabel("Days late (value-weighted)", color=INK_2, fontsize=9)
    _style(
        ax,
        "Days paid after due date, by customer segment",
        "Invoices fully settled in each quarter (Q4 2026 to 30 Nov)",
    )
    return _save(fig, path)


def collector_scorecard(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """CEI (3-month average) by credit controller against target."""
    df = con.execute("SELECT * FROM v_collector_scorecard ORDER BY cei_3m_avg").df()
    target = KPI_BY_KEY["cei_pct"].target
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    labels = [
        f"{n}  ({r}, {a} accts)"
        for n, r, a in zip(df["collector_name"], df["team_region"], df["accounts"], strict=True)
    ]
    ax.barh(labels, df["cei_3m_avg"], color=SERIES[0], height=0.6)
    for i, v in enumerate(df["cei_3m_avg"]):
        ax.text(v + 0.6, i, f"{v:.1f}%", va="center", fontsize=9, color=INK)
    ax.axvline(target, color="#dc3c3d", linewidth=1, linestyle=":")
    ax.set_ylim(-1.0, len(df) - 0.5)
    ax.text(target + 0.4, -0.85, f"Target {target:g}%", fontsize=8.5, color=INK_2)
    ax.set_xlim(40, 85)
    _style(ax, "Collection effectiveness by credit controller", "CEI, 3-month average to latest month end")
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    return _save(fig, path)


def dispute_reasons(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Disputed invoice value by reason, labelled with value share and extra days to pay."""
    df = con.execute("SELECT * FROM v_dispute_pareto ORDER BY value").df()
    fig, ax = plt.subplots(figsize=(8.5, 3.8))
    ax.barh(df["dispute_reason"], df["value"] / 1e6, color=SERIES[0], height=0.6)
    for i, row in enumerate(df.itertuples()):
        ax.text(
            row.value / 1e6 + 0.04,
            i,
            f"{row.value_share_pct:.0f}% of value · +{row.extra_days_vs_clean:.0f} days",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_xlim(0, df["value"].max() / 1e6 * 1.55)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"£{v:.1f}m"))
    _style(
        ax,
        "Disputed invoice value by reason",
        "Invoices raised since Jan 2025; days = extra delay vs undisputed invoices",
    )
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    return _save(fig, path)


CHARTS = {
    "dso_trend.png": dso_trend,
    "ageing_profile.png": ageing_profile,
    "segment_days_late.png": segment_lateness,
    "collector_cei.png": collector_scorecard,
    "dispute_reasons.png": dispute_reasons,
}


def render_all(con: duckdb.DuckDBPyConnection, out_dir: Path) -> list[Path]:
    """Write every chart into ``out_dir`` and return the paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    return [fn(con, out_dir / name) for name, fn in CHARTS.items()]

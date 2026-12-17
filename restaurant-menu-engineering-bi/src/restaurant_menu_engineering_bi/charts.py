"""Static PNG briefing charts (matplotlib, headless ``Agg`` backend) for the README and packs."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import duckdb  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from restaurant_menu_engineering_bi.menu_engineering import latest_complete_quarter, matrix  # noqa: E402

SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
POSITIVE, NEGATIVE = "#257de0", "#f47230"  # diverging poles


def _style(ax: plt.Axes) -> None:
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _title(fig: plt.Figure, title: str, subtitle: str) -> None:
    fig.text(0.01, 0.97, title, fontsize=13, fontweight="bold", color=TEXT, va="top")
    fig.text(0.01, 0.915, subtitle, fontsize=9.5, color=MUTED, va="top")


def _place_labels(fig: plt.Figure, ax: plt.Axes, xs, ys, names) -> None:
    """Greedy label placement: try four positions per point and keep the first that collides with nothing."""
    renderer = fig.canvas.get_renderer()
    taken = []
    for x, y in zip(xs, ys, strict=True):  # reserve the markers themselves
        px, py = ax.transData.transform((x, y))
        taken.append((px - 8, py - 8, px + 8, py + 8))
    candidates = (
        (7, 4, "left", "bottom"),
        (7, -4, "left", "top"),
        (-7, 4, "right", "bottom"),
        (-7, -4, "right", "top"),
    )
    for x, y, name in zip(xs, ys, names, strict=True):
        for dx, dy, ha, va in candidates:
            t = ax.annotate(
                name, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, fontsize=8.5
            )
            bb = t.get_window_extent(renderer)
            box = (bb.x0, bb.y0, bb.x1, bb.y1)
            ax_bb = ax.get_window_extent(renderer)
            inside = bb.x0 >= ax_bb.x0 and bb.x1 <= ax_bb.x1
            clash = any(box[0] < o[2] and o[0] < box[2] and box[1] < o[3] and o[1] < box[3] for o in taken)
            if inside and not clash:
                taken.append(box)
                break
            t.remove()
        else:  # nothing fits: fall back to the first position
            ax.annotate(name, (x, y), xytext=(7, 4), textcoords="offset points", fontsize=8.5)


def menu_matrix_chart(con: duckdb.DuckDBPyConnection, out: Path, category: str = "Mains") -> Path:
    """Scatter of menu mix vs contribution per unit with the two thresholds drawn in."""
    quarter = latest_complete_quarter(con)
    df = matrix(con, quarter, "All sites", category)
    fig, ax = plt.subplots(figsize=(9, 6))
    fig.subplots_adjust(top=0.85, left=0.09, right=0.97, bottom=0.1)
    pop, cm = df["popularity_threshold"].iloc[0], df["avg_cm_threshold"].iloc[0]
    ax.axvline(pop, color=MUTED, linestyle="--", linewidth=1)
    ax.axhline(cm, color=MUTED, linestyle="--", linewidth=1)
    ax.scatter(df["menu_mix_pct"], df["cm_per_unit"], s=70, color=SERIES[0], edgecolor="white", linewidth=2)
    x0, x1 = ax.get_xlim()
    ax.set_xlim(x0 - (x1 - x0) * 0.12, x1 + (x1 - x0) * 0.08)
    _place_labels(fig, ax, df["menu_mix_pct"], df["cm_per_unit"], df["item_name"])
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.yaxis.set_major_formatter(lambda v, _: f"£{v:.2f}")
    ax.set_xlabel("Menu mix (share of category units)", color=MUTED)
    ax.set_ylabel("Contribution per unit (ex VAT, after commission)", color=MUTED)
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    for label, x, y, ha, va in (
        ("PUZZLES", x0, y1, "left", "top"),
        ("STARS", x1, y1, "right", "top"),
        ("DOGS", x0, y0, "left", "bottom"),
        ("PLOWHORSES", x1, y0, "right", "bottom"),
    ):
        ax.text(x, y, label, ha=ha, va=va, fontsize=9, color=MUTED, fontweight="bold")
    _style(ax)
    _title(
        fig,
        f"Menu engineering matrix: {category}, all sites, {quarter}",
        "Dashed lines: popularity threshold (70% of an equal share) and unit-weighted average contribution",
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def monthly_kpi_chart(con: duckdb.DuckDBPyConnection, out: Path) -> Path:
    """Group net sales by month (top) and labour cost % by site (bottom): two panels, one axis each."""
    kpis = con.execute("SELECT * FROM v_site_month_kpis ORDER BY year_month").df()
    group = kpis.groupby("year_month", as_index=False)["net_sales"].sum()
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7.5), sharex=True, height_ratios=[1, 1.2])
    fig.subplots_adjust(top=0.86, left=0.09, right=0.86, bottom=0.08, hspace=0.25)
    x = range(len(group))
    ax1.bar(x, group["net_sales"] / 1000, color=SERIES[0], width=0.7)
    ax1.yaxis.set_major_formatter(lambda v, _: f"£{v:,.0f}k")
    ax1.set_title("Group net sales by month", loc="left", fontsize=10, color=TEXT)
    sites = sorted(kpis["site_name"].unique())
    for i, site in enumerate(sites):
        s = kpis[kpis["site_name"] == site].set_index("year_month").reindex(group["year_month"])
        ax2.plot(list(x), s["labour_pct"], color=SERIES[i], linewidth=2, label=site.replace("Saltmarsh ", ""))
    last = kpis[kpis["year_month"] == group["year_month"].iloc[-1]]
    ends = sorted(zip(last["labour_pct"], last["site_name"].str.replace("Saltmarsh ", ""), strict=True))
    placed: list[float] = []
    for y, name in ends:  # nudge end labels apart so they never overlap
        y = max(y, placed[-1] + 0.009) if placed else y
        placed.append(y)
        ax2.text(len(group) - 0.6, y, name, fontsize=8.5, color=TEXT, va="center")
    ax2.hlines(0.30, -0.4, len(group) - 0.8, color=MUTED, linestyle="--", linewidth=1, label="30% target")
    ax2.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax2.set_title("Labour cost as % of net sales, by site", loc="left", fontsize=10, color=TEXT)
    ax2.set_xticks(list(x), [pd.Timestamp(m).strftime("%b %y") for m in group["year_month"]])
    ax2.legend(frameon=False, fontsize=8, ncol=6, loc="upper left", bbox_to_anchor=(0, -0.1))
    for ax in (ax1, ax2):
        _style(ax)
    _title(
        fig,
        "Trading year Oct 2025 - Sep 2026",
        "Sales peak in December and August; Maidstone's labour % never meets target",
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def channel_margin_chart(con: duckdb.DuckDBPyConnection, out: Path) -> Path:
    """Where each £1 of net sales goes, by channel (stacked horizontal bars)."""
    df = con.execute("SELECT * FROM v_channel_margin ORDER BY cm_pct").df()
    fig, ax = plt.subplots(figsize=(9, 4))
    fig.subplots_adjust(top=0.72, left=0.2, right=0.97, bottom=0.12)
    parts = [
        ("cm_pct", "Contribution", SERIES[0]),
        ("food_cost_pct", "Food cost", SERIES[1]),
        ("commission_pct", "Aggregator commission", SERIES[2]),
    ]
    left = pd.Series(0.0, index=df.index)
    for col, label, color in parts:
        ax.barh(
            df["channel_name"],
            df[col],
            left=left,
            color=color,
            label=label,
            height=0.6,
            edgecolor="white",
            linewidth=2,
        )
        for i, (v, lft) in enumerate(zip(df[col], left, strict=True)):
            if v >= 0.08:
                ax.text(lft + v / 2, i, f"{v:.0%}", ha="center", va="center", fontsize=9, color="white")
        left = left + df[col]
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_xlim(0, 1)
    ax.legend(frameon=False, fontsize=8.5, ncol=3, loc="lower left", bbox_to_anchor=(0, 1.0))
    _style(ax)
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    _title(
        fig,
        "Where each £1 of net sales goes, by channel",
        "A delivery order keeps about half the contribution of the same food eaten in",
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def price_review_chart(con: duckdb.DuckDBPyConnection, out: Path) -> Path:
    """Contribution gained or lost per repriced item, relative to its category trend."""
    df = con.execute("SELECT * FROM v_price_review_impact ORDER BY cm_uplift_vs_expected").df()
    fig, ax = plt.subplots(figsize=(9, 5))
    fig.subplots_adjust(top=0.84, left=0.3, right=0.95, bottom=0.1)
    colors = [POSITIVE if v >= 0 else NEGATIVE for v in df["cm_uplift_vs_expected"]]
    labels = [f"{n} ({p:+.0%})" for n, p in zip(df["item_name"], df["price_change_pct"], strict=True)]
    ax.barh(labels, df["cm_uplift_vs_expected"], color=colors, height=0.6)
    ax.axvline(0, color=MUTED, linewidth=1)
    for i, v in enumerate(df["cm_uplift_vs_expected"]):
        label = f"+£{v:,.0f}" if v >= 0 else f"-£{-v:,.0f}"
        ha = "left" if v >= 0 else "right"
        ax.text(v + (150 if v >= 0 else -150), i, label, va="center", ha=ha, fontsize=8.5, color=TEXT)
    ax.xaxis.set_major_formatter(lambda v, _: f"£{v / 1000:,.0f}k")
    lo, hi = ax.get_xlim()
    ax.set_xlim(lo * 1.25, hi * 1.25)
    _style(ax)
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    _title(
        fig,
        "Spring price review: contribution vs expected, 13 weeks after",
        "Expected = before-period contribution x category volume trend. Label shows price change.",
    )
    fig.savefig(out, dpi=150)
    plt.close(fig)
    return out


def render_all(con: duckdb.DuckDBPyConnection, out_dir: str | Path) -> list[Path]:
    """Write every briefing chart to ``out_dir`` and return the paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    return [
        menu_matrix_chart(con, out / "menu_matrix_mains.png"),
        monthly_kpi_chart(con, out / "monthly_kpis.png"),
        channel_margin_chart(con, out / "channel_margin.png"),
        price_review_chart(con, out / "price_review_impact.png"),
    ]

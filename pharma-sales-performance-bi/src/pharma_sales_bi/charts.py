"""Static PNG charts for the README and the brand lead brief (matplotlib, Agg backend)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from pharma_sales_bi.metrics import monthly_trend, region_scorecard  # noqa: E402

BLUE, ORANGE, AQUA, INK, MUTED, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e3e5e8"


def _style(ax: plt.Axes) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def attainment_chart(con: duckdb.DuckDBPyConnection, out: Path) -> Path:
    """Horizontal bars: YTD target attainment by region, with a 100% reference line."""
    r = region_scorecard(con).sort_values("target_attainment")
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=150)
    colors = [BLUE if v >= 1 else ORANGE for v in r["target_attainment"]]
    ax.barh(r["region_name"], r["target_attainment"] * 100, color=colors, height=0.6)
    ax.axvline(100, color=INK, linewidth=1)
    for y, v in enumerate(r["target_attainment"] * 100):
        ax.text(3, y, f"{v:.1f}%", va="center", fontsize=8, color="white" if v >= 100 else INK)
    ax.set_xlim(0, max(110, r["target_attainment"].max() * 100 + 3))
    ax.set_xlabel("Net sales as % of target, year to date", color=MUTED, fontsize=9)
    ax.set_title("Target attainment by region (blue = on or above target)", loc="left", fontsize=11)
    _style(ax)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.grid(axis="y", visible=False)
    return _save(fig, out)


def share_chart(con: duckdb.DuckDBPyConnection, out: Path, regions: tuple[str, ...]) -> Path:
    """Rolling 3-month market share for selected regions against the UK total."""
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    for region, color in zip(("UK total", *regions), (MUTED, BLUE, ORANGE, AQUA), strict=False):
        t = monthly_trend(con, region)
        ax.plot(t["month_label"], t["market_share_3m"] * 100, color=color, linewidth=2, label=region)
        ax.text(len(t) - 0.6, t["market_share_3m"].iloc[-1] * 100, region, color=INK, fontsize=8, va="center")
    ax.set_ylabel("Share of class units, %", color=MUTED, fontsize=9)
    ax.set_title("Market share, rolling 3 months", loc="left", fontsize=11)
    ticks = list(range(0, len(t), 3))
    ax.set_xticks(ticks, [t["month_label"].iloc[i] for i in ticks])
    ax.set_xlim(-0.5, len(t) + 3.5)
    _style(ax)
    return _save(fig, out)


def calls_vs_penetration_chart(con: duckdb.DuckDBPyConnection, out: Path) -> Path:
    """Scatter: field effort (calls per eligible patient) against penetration, one dot per region."""
    r = region_scorecard(con)
    fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
    ax.scatter(r["calls_per_eligible_patient"], r["penetration"] * 100, s=60, color=BLUE, edgecolor="white")
    points = list(zip(r["region_name"], r["calls_per_eligible_patient"], r["penetration"] * 100, strict=True))
    for name, x, y in points:
        # Drop the label below the dot when a close neighbour on the right would sit under it.
        crowded = any(0 < x2 - x < 0.04 and abs(y2 - y) < 0.4 for _, x2, y2 in points)
        ax.annotate(name, (x, y), xytext=(6, -11 if crowded else 3), textcoords="offset points",
                    fontsize=8, color=INK)  # fmt: skip
    ax.set_xlabel("Calls per eligible patient, YTD", color=MUTED, fontsize=9)
    ax.set_ylabel("Penetration, %", color=MUTED, fontsize=9)
    ax.set_title("Field effort vs penetration by region", loc="left", fontsize=11)
    _style(ax)
    return _save(fig, out)


def _save(fig: plt.Figure, out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out, facecolor="white")
    plt.close(fig)
    return out


def render_all(con: duckdb.DuckDBPyConnection, out_dir: str | Path) -> list[Path]:
    """Render every README chart."""
    out_dir = Path(out_dir)
    r = region_scorecard(con)
    best = str(r.sort_values("target_attainment").iloc[-1]["region_name"])
    worst = str(r.sort_values("target_attainment").iloc[0]["region_name"])
    return [
        attainment_chart(con, out_dir / "target_attainment.png"),
        share_chart(con, out_dir / "market_share.png", (worst, best)),
        calls_vs_penetration_chart(con, out_dir / "calls_vs_penetration.png"),
    ]

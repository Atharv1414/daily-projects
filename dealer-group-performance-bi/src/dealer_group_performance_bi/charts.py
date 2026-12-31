"""Static PNG charts for the README and the monthly pack (matplotlib, Agg backend)."""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from dealer_group_performance_bi import kpis  # noqa: E402

BLUE, ORANGE, GREY, RED = "#2a6fdb", "#e8833a", "#9aa5b1", "#c0392b"
AGE_COLOURS = {"0-29": "#2a6fdb", "30-59": "#7fa7ea", "60-89": "#e8833a", "90+": "#c0392b"}


def _save(fig: plt.Figure, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    return path


def monthly_units_chart(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Group units by month against target, new and used side by side."""
    df = kpis.monthly_sales(con)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.8), sharey=False)
    for ax, kind in zip(axes, ["new", "used"], strict=True):
        part = df[df.stock_type == kind]
        labels = [m.strftime("%b") for m in part.month_start]
        ax.bar(labels, part.units, color=BLUE, label="Units sold")
        ax.plot(labels, part.unit_target, color=ORANGE, marker="o", label="Target")
        ax.set_title(f"{kind.capitalize()} cars: units vs target, 2026")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(frameon=False)
    return _save(fig, path)


def used_margin_chart(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Used-car gross per unit falls as cars age in stock."""
    df = kpis.used_margin_by_age(con)
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    ax.bar(df.age_band, df.total_gpu, color=[AGE_COLOURS[b] for b in df.age_band])
    for x, v, n in zip(df.age_band, df.total_gpu, df.units, strict=True):
        ax.text(x, v + 40, f"£{v:,.0f}\n({n} cars)", ha="center", fontsize=8)
    ax.set_title("Used car total gross per unit by days to sell")
    ax.set_xlabel("Days in stock when sold")
    ax.set_ylabel("£ per car")
    ax.set_ylim(0, df.total_gpu.max() * 1.25)
    ax.spines[["top", "right"]].set_visible(False)
    return _save(fig, path)


def stock_ageing_chart(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Average share of used stock in each age band across the 2026 week ends."""
    df = con.execute(
        """
        SELECT site_name, age_band, count(*) * 1.0 / sum(count(*)) OVER (PARTITION BY site_name) AS share
        FROM v_used_stock_weekly GROUP BY site_name, age_band ORDER BY site_name, age_band
        """
    ).df()
    pivot = df.pivot(index="site_name", columns="age_band", values="share").fillna(0)
    fig, ax = plt.subplots(figsize=(7, 3.8))
    left = None
    for band in ["0-29", "30-59", "60-89", "90+"]:
        vals = pivot[band] * 100
        ax.barh(pivot.index, vals, left=left, color=AGE_COLOURS[band], label=f"{band} days")
        left = vals if left is None else left + vals
    ax.set_xlabel("% of used stock (average week end, 2026)")
    ax.set_title("Used stock age profile by site")
    ax.legend(frameon=False, ncol=4, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.18))
    ax.spines[["top", "right"]].set_visible(False)
    return _save(fig, path)


def workshop_chart(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    """Workshop efficiency and overhead absorption by site."""
    df = kpis.workshop_by_site(con)
    fig, ax = plt.subplots(figsize=(7, 3.8))
    x = range(len(df))
    ax.bar([i - 0.2 for i in x], df.efficiency * 100, width=0.4, color=BLUE, label="Efficiency %")
    ax.bar([i + 0.2 for i in x], df.absorption * 100, width=0.4, color=ORANGE, label="Absorption %")
    ax.axhline(100, color=GREY, lw=1, ls="--")
    ax.set_xticks(list(x), df.site_name)
    ax.set_title("Workshop efficiency and overhead absorption, 2026")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    return _save(fig, path)


def render_all(con: duckdb.DuckDBPyConnection, out_dir: Path) -> list[Path]:
    """Write every chart to ``out_dir`` and return the paths."""
    out_dir.mkdir(parents=True, exist_ok=True)
    return [
        monthly_units_chart(con, out_dir / "monthly_units.png"),
        used_margin_chart(con, out_dir / "used_margin_by_age.png"),
        stock_ageing_chart(con, out_dir / "stock_ageing.png"),
        workshop_chart(con, out_dir / "workshop_absorption.png"),
    ]

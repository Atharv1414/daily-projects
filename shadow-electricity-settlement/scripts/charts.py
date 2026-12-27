"""Draws the README charts from the built marts. Needs matplotlib as well as requirements.txt."""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE = "#257de0", "#f47230"

plt.rcParams.update(
    {
        "font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 11,
        "text.color": INK,
        "axes.edgecolor": GRID,
        "axes.labelcolor": MUTED,
        "xtick.color": MUTED,
        "ytick.color": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)


def title(fig, headline: str, detail: str) -> None:
    fig.text(0.02, 0.95, headline, fontsize=14, fontweight="bold", va="top")
    fig.text(0.02, 0.875, detail, fontsize=10.5, color=MUTED, va="top")


def save(fig, name: str) -> None:
    fig.savefig(ROOT / "docs" / name, dpi=150, facecolor="white")
    plt.close(fig)


def causes_in_latest_run(db) -> None:
    rows = db.execute(
        """
        select cause_name, sum(open_gbp), sum(after_final_run_gbp)
        from marts.mart_claims where overcharged_gbp > 0
        group by cause_name order by sum(overcharged_gbp)
        """
    ).fetchall()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    fig.subplots_adjust(left=0.33, right=0.93, top=0.72, bottom=0.12)
    names = [r[0] for r in rows]
    late = [r[2] for r in rows]
    still_open = [r[1] for r in rows]
    ax.barh(names, late, height=0.5, color=BLUE, edgecolor="white", linewidth=1.5)
    ax.barh(
        names, still_open, left=late, height=0.5, color=ORANGE, edgecolor="white", linewidth=1.5
    )
    for i, total in enumerate(a + b for a, b in zip(late, still_open, strict=True)):
        ax.text(total + 90, i, f"£{total:,.0f}", va="center")
    ax.xaxis.set_major_formatter(lambda v, _: f"£{v:,.0f}")
    ax.set_axisbelow(True)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.tick_params(length=0)
    ax.spines["bottom"].set_visible(False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (BLUE, ORANGE)]
    fig.legend(
        handles,
        ["Final run has passed", "Can still be corrected"],
        loc="upper left",
        bbox_to_anchor=(0.012, 0.83),
        ncols=2,
        frameon=False,
        handlelength=1,
        handleheight=1,
    )
    share = sum(late) / (sum(late) + sum(still_open))
    title(
        fig,
        f"{share:.0%} of the overcharge is past the last correction date",
        "Overcharges left in the latest run, by cause",
    )
    save(fig, "overcharges_by_cause.png")


def difference_by_run(db) -> None:
    rows = db.execute(
        """
        with settled as (
            select runs.run_order, settlement.run_code, settlement.settlement_date,
                   sum(settlement.overcharged_gbp) as gbp
            from marts.fct_settlement as settlement
            inner join raw.settlement_runs as runs using (run_code)
            group by all
        )
        -- The same 46 days in every run, or the last bar would be smaller only for missing days.
        select run_code, sum(gbp) from settled
        where settlement_date in (select settlement_date from settled where run_code = 'RF')
        group by run_code, run_order order by run_order
        """
    ).fetchall()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    fig.subplots_adjust(left=0.09, right=0.97, top=0.76, bottom=0.12)
    ax.bar([r[0] for r in rows], [r[1] for r in rows], width=0.36, color=BLUE)
    for i, (_, gbp) in enumerate(rows):
        ax.text(i, gbp + 500, f"£{gbp:,.0f}", ha="center")
    ax.yaxis.set_major_formatter(lambda v, _: f"£{v / 1000:,.0f}K" if v else "0")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    title(
        fig,
        "Most of the overcharge goes away by itself. The rest does not",
        "Net overcharge on the same 46 days, from the interim run (II) to the final one (RF)",
    )
    save(fig, "overcharge_by_run.png")


def read_performance(db) -> None:
    rows = db.execute(
        "select run_code, our_actual_share, target_share from marts.mart_read_performance order by run_order"
    ).fetchall()
    fig, ax = plt.subplots(figsize=(9, 4.2))
    fig.subplots_adjust(left=0.08, right=0.86, top=0.76, bottom=0.12)
    runs = [r[0] for r in rows]
    ax.plot(runs, [r[1] for r in rows], color=BLUE, linewidth=2, marker="o", markersize=8)
    ax.plot(runs[1:], [r[2] for r in rows[1:]], color=MUTED, linewidth=1.5, linestyle=(0, (6, 4)))
    ax.annotate(
        f"{rows[0][1]:.1%}",
        (0, rows[0][1]),
        xytext=(0, 11),
        textcoords="offset points",
        ha="center",
    )
    ax.annotate(
        f"Real reads {rows[-1][1]:.1%}",
        (5, rows[-1][1]),
        xytext=(9, 3),
        textcoords="offset points",
        va="center",
    )
    ax.annotate(
        f"Target {rows[-1][2]:.0%}",
        (5, rows[-1][2]),
        xytext=(9, -11),
        textcoords="offset points",
        va="center",
        color=MUTED,
    )
    ax.set_ylim(0.84, 1.005)
    ax.set_yticks([0.85, 0.90, 0.95, 1.0])
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0%}")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.tick_params(length=0)
    ax.spines["left"].set_visible(False)
    title(
        fig,
        "Reads arrive too late for every target but the last",
        "Share of energy settled on real reads, by run. The axis starts at 84%",
    )
    save(fig, "real_reads_by_run.png")


if __name__ == "__main__":
    with duckdb.connect(str(ROOT / "target" / "warehouse.duckdb"), read_only=True) as connection:
        causes_in_latest_run(connection)
        difference_by_run(connection)
        read_performance(connection)

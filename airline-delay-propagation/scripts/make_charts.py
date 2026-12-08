"""Draws the README charts from the built marts (run after `dbt build`).

    pip install matplotlib && python scripts/make_charts.py
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
BLUE, ORANGE = "#257de0", "#f47230"  # categorical slots 1 and 2
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": TEXT, "text.color": TEXT,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "figure.dpi": 130,
})


def q(con: duckdb.DuckDBPyConnection, sql: str) -> list[tuple]:
    return con.execute(sql).fetchall()


def save(fig: plt.Figure, name: str) -> None:
    fig.tight_layout()
    fig.savefig(DOCS / name, facecolor="white")
    plt.close(fig)


def main() -> None:
    con = duckdb.connect(str(ROOT / "target" / "warehouse.duckdb"), read_only=True)

    # 1. Delay build-up through the day: new vs knock-on minutes (stacked).
    rows = q(con, "select sched_dep_hour_local, avg_primary_min, avg_reactionary_min "
                  "from marts.mart_delay_by_hour order by 1")
    hours = [r[0] for r in rows]
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(hours, [r[1] for r in rows], color=BLUE, width=0.8, label="new delay (primary)",
           edgecolor="white", linewidth=1)
    ax.bar(hours, [r[2] for r in rows], bottom=[r[1] for r in rows], color=ORANGE, width=0.8,
           label="knock-on delay (reactionary)", edgecolor="white", linewidth=1)
    ax.set_xlabel("scheduled departure hour (UK local)")
    ax.set_ylabel("average departure delay (min)")
    ax.set_title("Knock-on delay builds through the day", loc="left", fontweight="bold")
    ax.set_ylim(0, 12)
    ax.legend(frameon=False, loc="upper right", ncol=2)
    save(fig, "delay_by_hour.png")

    # 2. Delay multiplier by root cause.
    rows = q(con, "select root_cause, delay_multiplier, root_minutes from "
                  "marts.mart_propagation_multiplier where root_time_band = 'ALL' "
                  "and root_cause <> 'ALL' order by delay_multiplier")
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color=BLUE, height=0.6)
    for i, r in enumerate(rows):
        ax.text(r[1] + 0.03, i, f"{r[1]:.2f}x", va="center", color=TEXT)
    ax.axvline(1, color=MUTED, linewidth=1)
    ax.set_xlabel("minutes of delay caused per minute of root delay")
    ax.set_title("Weather and technical delays travel furthest", loc="left", fontweight="bold")
    ax.grid(axis="y", visible=False)
    save(fig, "multiplier_by_cause.png")

    # 3. Multiplier by time of day of the root delay.
    rows = q(con, "select root_time_band, delay_multiplier from marts.mart_propagation_multiplier "
                  "where root_cause = 'ALL' and root_time_band <> 'ALL' order by 1")
    fig, ax = plt.subplots(figsize=(8, 3.6))
    labels = [r[0][3:] for r in rows]
    ax.bar(labels, [r[1] for r in rows], color=BLUE, width=0.6)
    for i, r in enumerate(rows):
        ax.text(i, r[1] + 0.03, f"{r[1]:.2f}x", ha="center", color=TEXT)
    ax.set_ylabel("delay multiplier")
    ax.set_ylim(0, max(r[1] for r in rows) * 1.2)
    ax.set_title("A minute lost before 09:00 costs 2.15 minutes by night", loc="left",
                 fontweight="bold")
    ax.grid(axis="x", visible=False)
    save(fig, "multiplier_by_time.png")

    # 4. Turnaround buffer trade-off: OTP gain vs annual cost, two strategies.
    fig, ax = plt.subplots(figsize=(8, 4))
    for strategy, colour in (("every turn", BLUE), ("first turn only", ORANGE)):
        rows = q(con, "select buffer_min, otp_gain_pp, annual_cost_gbp from "
                      f"marts.mart_turnaround_buffer_whatif where strategy = '{strategy}' "
                      "order by 1")
        xs = [r[2] / 1e6 for r in rows]
        ys = [r[1] for r in rows]
        ax.plot(xs, ys, color=colour, linewidth=2, marker="o", markersize=7, label=strategy)
        for r, x, y in zip(rows, xs, ys):
            if r[0] and (strategy == "every turn" or r[0] == 20):
                ax.annotate(f"+{r[0]} min", (x, y), textcoords="offset points", xytext=(6, -12),
                            color=MUTED, fontsize=8)
    ax.set_xlabel("annual cost of the longer schedule (£ million)")
    ax.set_ylabel("OTP15 gain (percentage points)")
    ax.set_title("Turnaround buffers buy punctuality at about £1.3-2.6m a point",
                 loc="left", fontweight="bold")
    ax.legend(frameon=False, loc="lower right")
    save(fig, "buffer_tradeoff.png")

    # 5. OTP by base (single series).
    rows = q(con, "select base, otp15_arrival_pct, cancellation_pct from marts.mart_otp_scorecard "
                  "where grain = 'base' order by otp15_arrival_pct")
    net = q(con, "select otp15_arrival_pct from marts.mart_otp_scorecard where grain = 'network'")[0][0]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color=BLUE, height=0.6)
    for i, r in enumerate(rows):
        ax.text(r[1] + 0.15, i, f"{r[1]:.1f}%  ({r[2]:.1f}% cancelled)", va="center", color=TEXT)
    ax.axvline(net, color=MUTED, linewidth=1, linestyle="--")
    ax.text(net + 0.1, -0.75, f"network {net:.1f}%", color=MUTED, ha="left", va="bottom")
    ax.set_xlim(80, 95)
    ax.set_xlabel("arrivals within 15 minutes (%)")
    ax.set_title("On-time arrivals by base, Dec 2025 - Nov 2026", loc="left", fontweight="bold")
    ax.grid(axis="y", visible=False)
    save(fig, "otp_by_base.png")

    # 6. Monthly OTP (single series).
    rows = q(con, "select year_month, otp15_arrival_pct from marts.mart_otp_scorecard "
                  "where grain = 'month' order by 1")
    fig, ax = plt.subplots(figsize=(8, 3.4))
    ax.plot([r[0][2:] for r in rows], [r[1] for r in rows], color=BLUE, linewidth=2, marker="o",
            markersize=7)
    lo = min(rows, key=lambda r: r[1])
    ax.annotate(f"{lo[1]:.1f}%", (lo[0][2:], lo[1]), textcoords="offset points", xytext=(0, -16),
                ha="center", color=TEXT)
    ax.set_ylabel("OTP15 arrival (%)")
    ax.set_ylim(84, 91)
    ax.set_title("Monthly on-time arrivals: winter fog and storms bite", loc="left",
                 fontweight="bold")
    save(fig, "otp_by_month.png")


if __name__ == "__main__":
    main()

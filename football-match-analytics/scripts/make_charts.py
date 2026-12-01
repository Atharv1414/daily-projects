"""Render the README charts from the built warehouse.

Run after `dbt build`:  python scripts/make_charts.py  (needs duckdb and matplotlib).
The charts are presentation only; every number in them comes from the dbt marts.
"""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
INK = "#1f2933"
MUTED = "#7b8794"
BLUE = "#2563eb"
ORANGE = "#d97706"


def style(ax) -> None:
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(MUTED)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(colors=INK, labelsize=9)
    ax.grid(color="#e4e7eb", linewidth=0.8)
    ax.set_axisbelow(True)


def points_vs_expected(con: duckdb.DuckDBPyConnection) -> None:
    rows = con.sql(
        "select short_name, points, expected_points from marts.mart_league_table t "
        "join marts.dim_club c using (club_id)"
    ).fetchall()
    fig, ax = plt.subplots(figsize=(7.5, 5.2), dpi=110)
    style(ax)
    low, high = 20, 68
    ax.plot([low, high], [low, high], color=MUTED, linestyle="--", linewidth=1)
    ax.text(high - 1, high - 3, "points = expected", color=MUTED, fontsize=8, ha="right")
    for name, pts, xpts in rows:
        colour = BLUE if pts - xpts >= 0 else ORANGE
        ax.scatter(xpts, pts, s=46, color=colour, zorder=3)
        offset = (-30, -11) if name == "NET" else (5, 3)
        ax.annotate(name, (xpts, pts), xytext=offset, textcoords="offset points", fontsize=8,
                    color=INK)
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.set_xlabel("Expected points (from shot quality)", color=INK)
    ax.set_ylabel("Actual points", color=INK)
    ax.set_title("Above the line: more points than their chances deserved",
                 loc="left", color=INK, fontsize=11)
    fig.tight_layout()
    fig.savefig(DOCS / "points_vs_expected.png")
    plt.close(fig)


def position_by_round(con: duckdb.DuckDBPyConnection) -> None:
    clubs = {"Ravensworth United": BLUE, "Otterburn Athletic": ORANGE,
             "Marchbank Town": "#9333ea"}
    fig, ax = plt.subplots(figsize=(7.5, 4.4), dpi=110)
    style(ax)
    for name, colour in clubs.items():
        rows = con.sql(
            "select r.round_no, r.league_position from marts.mart_table_by_round r "
            "join marts.dim_club c using (club_id) where c.club_name = ? order by r.round_no",
            params=[name],
        ).fetchall()
        ax.plot([r for r, _ in rows], [p for _, p in rows], color=colour, linewidth=2,
                label=name)
    for change, label in ((13, "Otterburn change"), (23, "Marchbank change")):
        ax.axvline(change - 0.5, color=MUTED, linestyle=":", linewidth=1)
        ax.text(change - 0.3, 3.2, label, fontsize=7, color=MUTED)
    ax.invert_yaxis()
    ax.set_yticks([1, 4, 8, 12, 16])
    ax.set_xlabel("Round", color=INK)
    ax.set_ylabel("League position", color=INK)
    ax.set_title("League position after each round", loc="left", color=INK, fontsize=11,
                 pad=24)
    ax.legend(frameon=False, fontsize=8, loc="lower left", bbox_to_anchor=(0, 1.0), ncol=3)
    fig.tight_layout()
    fig.savefig(DOCS / "position_by_round.png")
    plt.close(fig)


def main() -> None:
    con = duckdb.connect(str(ROOT / "target" / "warehouse.duckdb"), read_only=True)
    points_vs_expected(con)
    position_by_round(con)
    print("wrote", DOCS / "points_vs_expected.png", "and", DOCS / "position_by_round.png")


if __name__ == "__main__":
    main()

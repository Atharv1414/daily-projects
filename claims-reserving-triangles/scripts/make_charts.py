"""Draws the README charts from the built DuckDB warehouse (run after `dbt build`)."""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
LINES = {
    "motor_own_damage": ("Motor own damage", "#1f5f8b"),
    "motor_bodily_injury": ("Motor bodily injury", "#c0392b"),
    "home_buildings": ("Home buildings", "#2e8b57"),
    "home_contents": ("Home contents", "#b8860b"),
}


def style(ax, title, xlabel, ylabel):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)


def development_patterns(con):
    df = con.sql(
        """
        select line_code, measure, dev_q, 1 / cdf_to_ultimate as developed
        from intermediate.int_cumulative_factors
        where valuation = 'current' and basis = 'selected' and dev_q <= 16
        order by dev_q
        """
    ).df()
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for code, (name, colour) in LINES.items():
        for measure, dash in (("incurred", "-"), ("paid", "--")):
            part = df[(df.line_code == code) & (df.measure == measure)]
            label = f"{name} ({measure})"
            ax.plot(part.dev_q, part.developed * 100, dash, color=colour, label=label)
    style(ax, "Share of ultimate developed, by age", "Development quarter", "% of ultimate")
    ax.legend(fontsize=7, ncol=2, frameon=False)
    fig.tight_layout()
    fig.savefig(DOCS / "development_patterns.png", dpi=120)


def hindsight(con):
    df = con.sql(
        """
        select line_code, method, 100 * sum(error_gbp) / sum(true_ultimate_gbp) as err
        from marts.fct_hindsight group by 1, 2
        """
    ).df()
    methods = ["chain_ladder_incurred", "chain_ladder_paid", "bornhuetter_ferguson", "cape_cod"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    width = 0.2
    for i, method in enumerate(methods):
        values = [
            df[(df.line_code == code) & (df.method == method)].err.iloc[0] for code in LINES
        ]
        xs = [j + (i - 1.5) * width for j in range(len(LINES))]
        ax.bar(xs, values, width, label=method.replace("_", " "))
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(range(len(LINES)), [v[0] for v in LINES.values()], fontsize=9)
    style(ax, "Hindsight: estimate vs simulated true ultimate", "", "Error, % of true ultimate")
    ax.legend(fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(DOCS / "hindsight_by_method.png", dpi=120)


def actual_vs_expected(con):
    df = con.sql(
        """
        select line_code, measure,
            sum(actual_emergence_gbp) / sum(expected_emergence_gbp) as ave
        from marts.fct_actual_vs_expected group by 1, 2
        """
    ).df()
    fig, ax = plt.subplots(figsize=(8, 4))
    names = [v[0] for v in LINES.values()]
    for i, measure in enumerate(("paid", "incurred")):
        values = [
            df[(df.line_code == code) & (df.measure == measure)].ave.iloc[0] for code in LINES
        ]
        ax.bar([j + (i - 0.5) * 0.35 for j in range(len(LINES))], values, 0.35, label=measure)
    ax.axhline(1, color="black", linewidth=0.8)
    ax.set_xticks(range(len(LINES)), names, fontsize=9)
    style(ax, "Actual vs expected development, last 4 quarters", "", "Actual / expected")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(DOCS / "actual_vs_expected.png", dpi=120)


def main():
    con = duckdb.connect(str(ROOT / "target" / "warehouse.duckdb"), read_only=True)
    development_patterns(con)
    hindsight(con)
    actual_vs_expected(con)


if __name__ == "__main__":
    main()

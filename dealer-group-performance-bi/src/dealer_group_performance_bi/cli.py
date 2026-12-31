"""Command-line entry point: ``dealer-bi build|report|charts|dashboard|all``."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from dealer_group_performance_bi import charts, dashboard, kpis
from dealer_group_performance_bi.data_generator import generate
from dealer_group_performance_bi.warehouse import build_warehouse, row_counts


def _report(con) -> str:
    card = kpis.scorecard(con)
    show = card.drop(columns=["is_total"]).copy()
    for col in [
        "target_attainment",
        "finance_penetration",
        "used_stock_over_90",
        "efficiency",
        "utilisation",
        "absorption",
    ]:
        show[col] = (show[col] * 100).round(1).astype(str) + "%"
    for col in ["vehicle_gross", "aftersales_gross", "used_gpu"]:
        show[col] = show[col].map(lambda v: f"£{v:,.0f}")
    lost = kpis.aged_stock_cost(con)
    with pd.option_context("display.width", 250, "display.max_columns", 20):
        body = show.to_string(index=False)
    return (
        "Northvale Motor Group: 2026 site scorecard (fictional data)\n\n"
        f"{body}\n\n"
        f"Used cars that took 90+ days to sell: {lost['units']}, "
        f"gross given up vs the 0-59 day average: £{lost['gross_lost']:,.0f}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dealer-bi", description=__doc__)
    parser.add_argument("command", choices=["build", "report", "charts", "dashboard", "all"])
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--db", default=None, help="DuckDB file to write or rebuild (default: in memory)")
    args = parser.parse_args(argv)

    con = build_warehouse(generate(args.seed), args.db or ":memory:")
    if args.command in ("build", "all"):
        for name, n in row_counts(con).items():
            print(f"{name:<22}{n:>8,}")
    if args.command in ("report", "all"):
        print(_report(con))
    if args.command in ("charts", "all"):
        for p in charts.render_all(con, args.out / "charts"):
            print(f"chart: {p}")
    if args.command in ("dashboard", "all"):
        print(f"dashboard: {dashboard.build_dashboard(con, args.out / 'dashboard.html')}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

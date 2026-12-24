"""Command-line interface: ``pharma-bi build | kpis | findings | dashboard | excel | charts``."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from pharma_sales_bi.charts import render_all
from pharma_sales_bi.dashboard import render_dashboard
from pharma_sales_bi.data_generator import generate
from pharma_sales_bi.excel_export import export_excel
from pharma_sales_bi.metrics import findings, national_kpis, region_scorecard
from pharma_sales_bi.warehouse import build_warehouse, row_counts


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pharma-bi", description=__doc__)
    p.add_argument("--seed", type=int, default=42, help="random seed for the synthetic data")
    sub = p.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the DuckDB warehouse file")
    b.add_argument("--db", default="output/pharma_sales.duckdb")
    sub.add_parser("kpis", help="print the UK and regional KPI scorecard")
    sub.add_parser("findings", help="print the data-driven findings")
    d = sub.add_parser("dashboard", help="write the standalone HTML dashboard")
    d.add_argument("--out", default="output/dashboard.html")
    e = sub.add_parser("excel", help="write the Excel KPI pack")
    e.add_argument("--out", default="output/kpi_pack.xlsx")
    c = sub.add_parser("charts", help="render the PNG charts")
    c.add_argument("--out-dir", default="docs/images")
    a = sub.add_parser("all", help="dashboard, Excel pack and charts in one go")
    a.add_argument("--out-dir", default="output")
    return p


def main(argv: list[str] | None = None) -> int:
    """Entry point."""
    args = _parser().parse_args(argv)
    data = generate(seed=args.seed)
    if args.command == "build":
        con = build_warehouse(data, args.db)
        for table, n in row_counts(con).items():
            print(f"{table:<20}{n:>7,} rows")
        print(f"Warehouse written to {args.db}")
        con.close()
        return 0
    con = build_warehouse(data)
    if args.command == "kpis":
        k = national_kpis(con)
        print(f"UK {k.period_label}: net sales £{k.net_sales_ytd:,.0f} ({k.net_sales_growth:+.1%} vs LY), "
              f"{k.target_attainment:.1%} of target, share {k.market_share:.1%}, "
              f"penetration {k.penetration:.1%}")  # fmt: skip
        cols = ["region_name", "net_sales_ytd", "net_sales_growth", "target_attainment", "market_share",
                "penetration", "net_patient_adds", "calls_per_eligible_patient"]  # fmt: skip
        with pd.option_context("display.width", 160, "display.max_columns", 20):
            print(region_scorecard(con)[cols].to_string(index=False))
    elif args.command == "findings":
        for f in findings(con):
            print(f"- {f}")
    elif args.command == "dashboard":
        print(f"Dashboard written to {render_dashboard(con, args.out)}")
    elif args.command == "excel":
        print(f"Excel pack written to {export_excel(con, args.out)}")
    elif args.command == "charts":
        for path in render_all(con, args.out_dir):
            print(f"Chart written to {path}")
    elif args.command == "all":
        out = Path(args.out_dir)
        print(f"Dashboard written to {render_dashboard(con, out / 'dashboard.html')}")
        print(f"Excel pack written to {export_excel(con, out / 'kpi_pack.xlsx')}")
    return 0

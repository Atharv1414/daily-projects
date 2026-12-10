"""Command-line interface: ``ar-bi <command>``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from . import __version__
from .charts import render_all
from .dashboard import write_dashboard
from .metrics import DIMENSIONS, kpi_catalogue_markdown, kpi_summary
from .quality import run_checks
from .warehouse import DEFAULT_DB, PROJECT_ROOT, build, connect

RAG_LABEL = {"green": "green", "amber": "amber", "red": "red", "none": "-"}


def _display(path: Path) -> str:
    """Show a path relative to the working directory when it is inside it."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd()))
    except ValueError:
        return str(path)


def _print_checks(db: Path) -> bool:
    with connect(db) as con:
        results = run_checks(con)
    for r in results:
        print(f"[{'PASS' if r.passed else 'FAIL'}] {r.name}: {r.detail}")
    return all(r.passed for r in results)


def cmd_build(args: argparse.Namespace) -> int:
    result = build(args.db, seed=args.seed)
    for table, count in result.row_counts.items():
        print(f"{table:<24}{count:>10,} rows")
    print(f"Warehouse written to {_display(result.db_path)}")
    return 0 if _print_checks(args.db) else 1


def cmd_check(args: argparse.Namespace) -> int:
    return 0 if _print_checks(args.db) else 1


def cmd_kpis(args: argparse.Namespace) -> int:
    dimension, member = "All", "All"
    if args.by:
        dimension, _, member = args.by.partition("=")
        dimension = dimension.strip().title()
        member = member.strip()
    with connect(args.db) as con:
        summary = kpi_summary(con, dimension, member)
    print(f"KPIs for {member if dimension != 'All' else 'all customers'} · {summary['month'].iloc[0]}")
    for row in summary.itertuples():
        target = "" if pd.isna(row.target) else f"target {row.target:g}"
        print(f"  {row.kpi:<32}{row.display:>12}   {target:<14}{RAG_LABEL[row.rag]}")
    return 0


def cmd_scorecard(args: argparse.Namespace) -> int:
    with connect(args.db) as con:
        df = con.execute("SELECT * FROM v_collector_scorecard ORDER BY cei_rank").df()
    df["closing_ar"] = df["closing_ar"].map(lambda v: f"£{v / 1e6:.2f}m")
    df["collected_3m"] = df["collected_3m"].map(lambda v: f"£{v / 1e6:.2f}m")
    print(df.to_string(index=False))
    return 0


def cmd_worklist(args: argparse.Namespace) -> int:
    with connect(args.db) as con:
        df = con.execute(
            "SELECT overdue_rank AS rank, customer_name, segment, region, risk_band AS band, "
            "ROUND(overdue) AS overdue, ROUND(over_90) AS over_90, credit_utilisation_pct AS limit_pct, "
            "weighted_days_late_6m AS days_late, next_action "
            "FROM v_customer_risk WHERE overdue > 0 ORDER BY overdue_rank LIMIT ?",
            [args.top],
        ).df()
    print(df.to_string(index=False))
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    with connect(args.db) as con:
        path = write_dashboard(con, args.out)
    print(f"Dashboard written to {_display(path)}")
    return 0


def cmd_charts(args: argparse.Namespace) -> int:
    with connect(args.db) as con:
        paths = render_all(con, args.out)
    for p in paths:
        print(f"Chart written to {_display(p)}")
    return 0


def cmd_docs(args: argparse.Namespace) -> int:
    args.out.write_text(kpi_catalogue_markdown(), encoding="utf-8")
    print(f"KPI catalogue written to {_display(args.out)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ar-bi", description="Accounts receivable and collections BI: warehouse, KPIs and dashboard."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="DuckDB warehouse file")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("build", help="generate data, build the warehouse and run quality checks")
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=cmd_build)

    sub.add_parser("check", help="run the reconciliation checks").set_defaults(func=cmd_check)

    p = sub.add_parser("kpis", help="latest-month KPIs with targets and RAG status")
    p.add_argument(
        "--by",
        help=f"slice as DIMENSION=MEMBER, dimension one of {DIMENSIONS[1:]}, "
        "e.g. --by 'segment=Housebuilder'",
    )
    p.set_defaults(func=cmd_kpis)

    sub.add_parser("scorecard", help="credit controller scorecard").set_defaults(func=cmd_scorecard)

    p = sub.add_parser("worklist", help="customers to chase, largest overdue first")
    p.add_argument("--top", type=int, default=10)
    p.set_defaults(func=cmd_worklist)

    p = sub.add_parser("dashboard", help="write the offline HTML dashboard")
    p.add_argument("--out", type=Path, default=PROJECT_ROOT / "dashboard")
    p.set_defaults(func=cmd_dashboard)

    p = sub.add_parser("charts", help="write PNG charts")
    p.add_argument("--out", type=Path, default=PROJECT_ROOT / "docs" / "images")
    p.set_defaults(func=cmd_charts)

    p = sub.add_parser("docs", help="regenerate docs/KPI_DEFINITIONS.md")
    p.add_argument("--out", type=Path, default=PROJECT_ROOT / "docs" / "KPI_DEFINITIONS.md")
    p.set_defaults(func=cmd_docs)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``ar-bi`` console script."""
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return 2

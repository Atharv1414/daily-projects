"""Command-line interface: ``menu-bi <command>``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from restaurant_menu_engineering_bi import __version__, charts, dashboard, data_generator, warehouse
from restaurant_menu_engineering_bi.menu_engineering import latest_complete_quarter, matrix, recommendations
from restaurant_menu_engineering_bi.semantic import METRICS, SemanticError, format_value, query

DEFAULT_RAW = Path("data/raw")
DEFAULT_DB = Path("reports/menu_bi.duckdb")


def _print(df: pd.DataFrame) -> None:
    with pd.option_context("display.width", 200, "display.max_columns", 30, "display.max_rows", 200):
        print(df.to_string(index=False))


def _open(db: Path):
    if not db.exists():
        raise SystemExit(f"warehouse {db} not found: run `menu-bi build` first")
    return warehouse.connect(db, read_only=True)


def cmd_generate(args: argparse.Namespace) -> int:
    counts = data_generator.generate(args.raw, seed=args.seed)
    for name, n in counts.items():
        print(f"{name:<16} {n:>9,} rows")
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    if not (args.raw / "check_lines.csv").exists():
        print(f"no raw exports in {args.raw}; generating with seed {args.seed}")
        data_generator.generate(args.raw, seed=args.seed)
    args.db.parent.mkdir(parents=True, exist_ok=True)
    args.db.unlink(missing_ok=True)
    con = warehouse.connect(args.db)
    summary = warehouse.build(con, args.raw)
    con.close()
    print(f"built {args.db}")
    for t, n in summary.tables.items():
        print(f"  {t:<24} {n:>9,}")
    print("data-quality checks:")
    for sev, name, rows in summary.dq:
        flag = "PASS" if sev == "error" and rows == 0 else sev.upper()
        print(f"  [{flag:<4}] {name}: {rows:,}")
    return 0


def cmd_kpis(args: argparse.Namespace) -> int:
    con = _open(args.db)
    df = con.execute(
        """
        SELECT site_name AS site,
               round(sum(net_sales)) AS net_sales,
               round(1 - sum(food_cost) / sum(net_sales), 3) AS gp_pct,
               round(sum(labour_cost) / sum(net_sales), 3) AS labour_pct,
               round((sum(food_cost) + sum(labour_cost)) / sum(net_sales), 3) AS prime_cost_pct,
               round(sum(dine_in_sales) / sum(dine_in_covers), 2) AS spend_per_head,
               round(sum(net_sales) / sum(labour_hours), 1) AS sales_per_labour_hour
        FROM v_site_month_kpis GROUP BY site ORDER BY net_sales DESC
        """
    ).df()
    _print(df)
    return 0


def cmd_matrix(args: argparse.Namespace) -> int:
    con = _open(args.db)
    df = matrix(con, args.quarter, args.site, args.category)
    if df.empty:
        print("no rows: check --quarter, --site and --category")
        return 1
    cols = ["category", "item_name", "units", "menu_mix_pct", "cm_per_unit", "total_cm", "menu_class"]
    print(f"Menu engineering - {args.site}, {args.quarter or latest_complete_quarter(con)}\n")
    _print(df[cols])
    print()
    for line in recommendations(df):
        print("* " + line)
    return 0


def cmd_metric(args: argparse.Namespace) -> int:
    con = _open(args.db)
    where = dict(w.split("=", 1) for w in args.where)
    try:
        df = query(con, args.metrics, args.by, where)
    except SemanticError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for m in args.metrics:
        df[m] = df[m].map(lambda v, m=m: format_value(m, v))
    _print(df)
    return 0


def cmd_price_review(args: argparse.Namespace) -> int:
    _print(_open(args.db).execute("SELECT * FROM v_price_review_impact").df())
    return 0


def cmd_channels(args: argparse.Namespace) -> int:
    _print(_open(args.db).execute("SELECT * FROM v_channel_margin ORDER BY net_sales DESC").df())
    return 0


def cmd_charts(args: argparse.Namespace) -> int:
    for p in charts.render_all(_open(args.db), args.out):
        print(f"wrote {p}")
    return 0


def cmd_dashboard(args: argparse.Namespace) -> int:
    print(f"wrote {dashboard.build_dashboard(_open(args.db), args.out)}")
    return 0


def cmd_metrics(_: argparse.Namespace) -> int:
    for m in METRICS.values():
        print(f"{m.name:<14} {m.description}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="menu-bi", description="Saltmarsh Kitchen Group menu engineering BI")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="DuckDB warehouse file")
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="write synthetic raw EPOS exports")
    g.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    g.add_argument("--seed", type=int, default=42)
    g.set_defaults(func=cmd_generate)

    b = sub.add_parser("build", help="load raw exports into the warehouse and run DQ checks")
    b.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    b.add_argument("--seed", type=int, default=42)
    b.set_defaults(func=cmd_build)

    sub.add_parser("kpis", help="site P&L KPIs for the year").set_defaults(func=cmd_kpis)

    m = sub.add_parser("matrix", help="menu-engineering matrix and actions")
    m.add_argument("--quarter", help="e.g. 2026-Q3 (default: latest complete quarter)")
    m.add_argument("--site", default="All sites", help='e.g. "Saltmarsh Margate"')
    m.add_argument("--category", help="Starters, Mains, Sides, Desserts or Drinks")
    m.set_defaults(func=cmd_matrix)

    q = sub.add_parser("metric", help="query the semantic layer")
    q.add_argument("metrics", nargs="+")
    q.add_argument("--by", nargs="*", default=[])
    q.add_argument("--where", nargs="*", default=[], help="dimension=value filters")
    q.set_defaults(func=cmd_metric)

    sub.add_parser("metrics", help="list governed metric definitions").set_defaults(func=cmd_metrics)
    sub.add_parser("price-review", help="impact of the spring price review").set_defaults(
        func=cmd_price_review
    )
    sub.add_parser("channels", help="channel margin economics").set_defaults(func=cmd_channels)

    c = sub.add_parser("charts", help="render PNG briefing charts")
    c.add_argument("--out", type=Path, default=Path("docs"))
    c.set_defaults(func=cmd_charts)

    d = sub.add_parser("dashboard", help="write the interactive HTML dashboard")
    d.add_argument("--out", type=Path, default=Path("reports/dashboard.html"))
    d.set_defaults(func=cmd_dashboard)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)

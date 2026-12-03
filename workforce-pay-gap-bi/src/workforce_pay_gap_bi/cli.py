"""wpg: build the warehouse, validate it, print the statutory report, query metrics as a
given user, and render the dashboard and charts."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import pandas as pd

from . import dashboard, semantic
from .generator import generate
from .security import USERS, AccessDenied
from .validation import run_all
from .warehouse import build

ROOT = Path.cwd()


def _connect(args: argparse.Namespace):
    start = time.perf_counter()
    data = generate(seed=args.seed, scale=args.scale)
    elapsed = round(time.perf_counter() - start, 2)
    con, report = build(data, path=args.db)
    report.seconds_by_step["generate"] = elapsed
    return data, con, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wpg", description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--db", default=":memory:", help="DuckDB file (default: in memory)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("build", help="build and print table sizes and timings")
    sub.add_parser("validate", help="run data-quality and reconciliation checks")
    sub.add_parser("gpg", help="print the statutory gender pay gap report")
    q = sub.add_parser("metrics", help="query the semantic layer as a user")
    q.add_argument("metrics", nargs="+")
    q.add_argument("--as", dest="user", default="exec.ceo", choices=sorted(USERS))
    q.add_argument("--by", nargs="*", default=[])
    d = sub.add_parser("dashboard", help="render the HTML dashboard and README charts")
    d.add_argument("--as", dest="user", default="exec.ceo", choices=sorted(USERS))
    d.add_argument("--out", default="reports/dashboard")
    args = parser.parse_args(argv)
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 20)

    data, con, report = _connect(args)
    if args.command == "build":
        for step, secs in report.seconds_by_step.items():
            print(f"{step:<22} {secs:>7.3f} s")
        for table, rows in report.row_counts.items():
            print(f"{table:<28} {rows:>9,}")
        return 0
    if args.command == "validate":
        checks = run_all(con, data)
        for c in checks:
            print(f"{'PASS' if c.passed else 'FAIL'}  {c.name}  ({c.detail})")
        failed = sum(not c.passed for c in checks)
        print(f"\n{len(checks) - failed}/{len(checks)} checks passed")
        return 1 if failed else 0
    if args.command == "gpg":
        print(con.execute("SELECT * FROM mart_gpg_summary").df().to_string(index=False))
        print()
        print(
            con.execute(
                "SELECT report_year, quartile_name, employees, pct_female, pct_male "
                "FROM mart_gpg_quartiles WHERE report_year = 2026"
            )
            .df()
            .to_string(index=False)
        )
        return 0
    user = USERS[args.user]
    if args.command == "metrics":
        try:
            print(semantic.query(con, args.metrics, user, by=tuple(args.by)).to_string(index=False))
        except (AccessDenied, semantic.MetricError) as err:
            print(f"error: {err}", file=sys.stderr)
            return 2
        return 0
    out = ROOT / args.out / user.user_id
    pages = dashboard.build_dashboard(con, user, out)
    charts = dashboard.readme_charts(con, USERS["exec.ceo"], ROOT / "docs")
    print(f"wrote {len(pages)} pages to {out} and {len(charts)} charts to docs/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

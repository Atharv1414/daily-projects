"""Command line: build and check the warehouse, ask for metrics, write the dashboards."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd

from .dashboard import write_dashboards
from .generator import generate
from .security import USERS, AccessError, user_named
from .semantic import DIMENSIONS, METRICS, MetricError, query
from .validation import run_checks
from .warehouse import build


def formatted(frame: pd.DataFrame) -> pd.DataFrame:
    styles = {
        "£": lambda v: f"£{v:,.0f}",
        "%": lambda v: f"{v:.2%}",
        "bps": lambda v: f"{v * 1e4:.0f} bps",
        "count": lambda v: f"{v:,.0f}",
    }
    out = frame.copy()
    for name in out.columns:
        if name in METRICS:
            style = styles[METRICS[name].unit]
            out[name] = ["-" if pd.isna(v) else style(v) for v in out[name]]
        elif name == "month_end":
            out[name] = pd.to_datetime(out[name]).dt.date
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ifrs9", description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="build and run every control")
    commands.add_parser("dashboard", help="write reports/*.html").add_argument(
        "--out", type=Path, default=Path("reports")
    )
    ask = commands.add_parser("metrics", help="query the semantic layer")
    ask.add_argument("names", nargs="+", choices=list(METRICS), metavar="metric")
    ask.add_argument("--by", nargs="*", default=[], choices=list(DIMENSIONS))
    ask.add_argument("--as", dest="user", default="cro", help=f"one of {', '.join(USERS)}")
    ask.add_argument("--from", dest="start", type=date.fromisoformat)
    ask.add_argument("--to", dest="end", type=date.fromisoformat)
    commands.add_parser("definitions", help="list the metrics")
    args = parser.parse_args(argv)

    if args.command == "definitions":
        for metric in METRICS.values():
            print(f"{metric.name:<18} {metric.unit:<6} {metric.meaning}")
        return 0
    extracts = generate(args.seed)
    con = build(extracts)
    if args.command == "metrics":
        try:
            user = user_named(args.user)
            frame = query(con, user, args.names, args.by, start=args.start, end=args.end)
        except (AccessError, MetricError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        print(formatted(frame).to_string(index=False))
        return 0
    checks = run_checks(con, extracts)
    for check in checks:
        print(f"{'PASS' if check.passed else 'FAIL'}  {check.name}: {check.detail}")
    if not all(c.passed for c in checks):
        return 1
    if args.command == "dashboard":
        for path in write_dashboards(con, checks, args.out):
            print(f"wrote {path} ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

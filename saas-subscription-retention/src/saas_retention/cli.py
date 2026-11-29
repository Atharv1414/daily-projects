"""Command-line interface: ``saas-retention report`` and ``saas-retention generate``."""

from __future__ import annotations

import argparse
from pathlib import Path

from saas_retention.report import export_data, format_summary, run_analysis


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="saas-retention", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text, default in (
        ("report", "run the analysis, print a summary and write charts", "docs"),
        ("generate", "write the synthetic accounts and snapshots to CSV", "data/raw"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--accounts", type=int, default=2500, help="number of accounts (default 2500)")
        p.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
        p.add_argument("--out", type=Path, default=Path(default), help=f"output folder (default {default})")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "generate":
        for path in export_data(args.out, args.accounts, args.seed):
            print(f"wrote {path}")
        return 0
    summary = run_analysis(args.accounts, args.seed, out_dir=args.out)
    print(format_summary(summary))
    print(f"\nCharts and summary.json written to {args.out}/")
    return 0

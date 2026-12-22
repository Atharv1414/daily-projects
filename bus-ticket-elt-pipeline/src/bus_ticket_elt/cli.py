"""Command-line interface: ``bus-elt generate | run | report``."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from . import __version__
from .data_generator import generate
from .pipeline import connect, run
from .report import warehouse_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="bus-elt", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="write the synthetic landing zone")
    gen.add_argument("--out", type=Path, default=Path("data"))
    gen.add_argument("--seed", type=int, default=42)

    r = sub.add_parser("run", help="load new files into the warehouse")
    r.add_argument("--data", type=Path, default=Path("data"))
    r.add_argument("--db", type=Path, default=Path("warehouse.duckdb"))
    r.add_argument("--through", type=date.fromisoformat, help="last business day to load (YYYY-MM-DD)")

    rep = sub.add_parser("report", help="print the warehouse health and revenue report")
    rep.add_argument("--db", type=Path, default=Path("warehouse.duckdb"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "generate":
        out = generate(args.out, seed=args.seed)
        print(f"Wrote {sum(1 for _ in (out / 'landing').glob('*/*.csv'))} ticket files to {out / 'landing'}")
    elif args.command == "run":
        summary = run(args.data, args.db, through=args.through)
        print(json.dumps(summary.as_dict(), indent=2))
    else:
        con = connect(args.db)
        try:
            print(warehouse_report(con))
        finally:
            con.close()
    return 0

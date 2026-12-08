"""Command line: `motor-pricing run`, `motor-pricing data`.

motor-pricing run [--policies 40000] [--bootstrap 200] [--seed 7] [--out reports]
motor-pricing data [--policies 40000] [--seed 7] --out data/
"""

from __future__ import annotations

import argparse
import logging
import sys
from dataclasses import replace
from pathlib import Path

from .config import PricingError, Settings
from .generator import generate_book


def _settings(args: argparse.Namespace) -> Settings:
    base = Settings.from_env()
    return replace(
        base,
        policies_per_year=args.policies or base.policies_per_year,
        seed=args.seed if args.seed is not None else base.seed,
        bootstrap_samples=args.bootstrap if args.bootstrap is not None else base.bootstrap_samples,
        output_dir=Path(args.out),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="motor-pricing", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("run", "run the full pricing study and write reports"),
        ("data", "write the generated policy and claims tables as CSV"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--policies", type=int, default=None, help="policies per year")
        p.add_argument("--seed", type=int, default=None)
        p.add_argument("--bootstrap", type=int, default=None, help="bootstrap resamples")
        p.add_argument("--out", default="reports" if name == "run" else "data")
        p.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        settings = _settings(args)
        if args.command == "data":
            book = generate_book(settings)
            out = Path(args.out)
            out.mkdir(parents=True, exist_ok=True)
            book.policies.to_csv(out / "policies.csv", index=False)
            book.claims.to_csv(out / "claims.csv", index=False)
            print(
                f"wrote {len(book.policies):,} policy rows and {len(book.claims):,} claims to {out}"
            )
            return 0
        # imported here so `data` does not pay for scikit-learn and matplotlib
        from .pipeline import run_study
        from .reporting import summary_lines, write_report

        result = run_study(settings)
        paths = write_report(result, settings.output_dir)
        print("\n".join(summary_lines(result)))
        print(f"\nreport: {paths['report']}  metrics: {paths['metrics']}")
        return 0
    except PricingError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

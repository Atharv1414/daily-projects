"""Command line: run the study, write a call list, or print the pilot checks."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

from retention_uplift.cleaning import DataError, check_experiment, clean
from retention_uplift.config import Settings
from retention_uplift.generator import generate_pilot


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="retention-uplift", description=__doc__)
    parser.add_argument("--customers", type=int, help="pilot size (default 80,000)")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--verbose", action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="full study: report, metrics and charts")
    run.add_argument("--out", type=Path, default=Path("reports"))
    calls = commands.add_parser("call-list", help="who to offer the discount to, best first")
    calls.add_argument("--out", type=Path, help="CSV file; prints the first rows if omitted")
    calls.add_argument("--limit", type=int, help="most customers the team can call")
    again = commands.add_parser("robustness", help="repeat the study on fresh pilots")
    again.add_argument("--repeats", type=int, default=12)
    again.add_argument("--out", type=Path, default=Path("reports/robustness.csv"))
    commands.add_parser("check", help="clean the export and check the split was random")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING, format="%(levelname)s %(message)s"
    )
    try:
        settings = Settings.from_env(customers=args.customers, seed=args.seed)
        if args.command == "check":
            table, log = clean(generate_pilot(settings.customers, settings.seed).raw)
            print(log.to_frame().to_string(index=False))
            print(check_experiment(table))
            return 0

        if args.command == "robustness":
            from retention_uplift.robustness import repeat_study

            frame = repeat_study(settings, args.repeats)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            frame.round(3).to_csv(args.out, index=False)
            print(frame.round(3).to_string(index=False))
            wins = int((frame["uplift_profit"] > frame["risk_profit"]).sum())
            print(
                f"uplift made more than churn risk in {wins} of {len(frame)} pilots; "
                f"average per 1,000: {frame['uplift_profit'].mean():,.0f} against "
                f"{frame['risk_profit'].mean():,.0f}, best possible "
                f"{frame['best_possible'].mean():,.0f}"
            )
            return 0

        from retention_uplift.pipeline import call_list, run  # slow imports only when needed

        started = time.perf_counter()
        study = run(settings)
        if args.command == "call-list":
            frame = call_list(study, args.limit)
            if args.out:
                frame.to_csv(args.out, index=False)
                print(f"wrote {len(frame):,} customers to {args.out}")
            else:
                print(frame.head(10).to_string(index=False))
                worth = int((study.gain > 0).sum())
                print(f"{worth:,} of {len(study.gain):,} test customers are worth an offer")
            return 0

        from retention_uplift.reporting import write_all

        write_all(study, args.out)
        columns = ["policy", "share_offered", "profit_per_1000", "low", "high"]
        print(study.policies[columns].round(3).to_string(index=False))
        print(f"chosen model: {study.chosen}. Report in {args.out}/report.md")
        print(f"finished in {time.perf_counter() - started:.0f} s")
    except (DataError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

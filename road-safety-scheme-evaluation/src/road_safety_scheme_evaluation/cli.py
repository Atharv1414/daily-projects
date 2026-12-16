"""Command line: make the data, write the report, or mark the methods."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from . import charts
from .clean import DataError
from .config import World
from .evaluate import ALL
from .generate import generate
from .model import FitError
from .report import analyse, write
from .simulate import run, summarise

log = logging.getLogger("road_safety")


def parser() -> argparse.ArgumentParser:
    out = argparse.ArgumentParser(prog="road-safety", description=__doc__)
    out.add_argument("--data", type=Path, default=Path("data/raw"), help="folder of raw files")
    out.add_argument("--reports", type=Path, default=Path("reports"))
    out.add_argument("--docs", type=Path, default=Path("docs"), help="folder for charts")
    commands = out.add_subparsers(dest="command", required=True)
    make = commands.add_parser("generate", help="make the raw files")
    make.add_argument("--seed", type=int, default=World.seed)
    make.add_argument("--sites", type=int, default=World.sites)
    commands.add_parser("report", help="clean, analyse and write the findings and charts")
    check = commands.add_parser("validate", help="mark the methods where the truth is known")
    check.add_argument("--worlds", type=int, default=200)
    return out


def command_generate(args: argparse.Namespace) -> None:
    truth = generate(World(seed=args.seed, sites=args.sites), args.data)
    log.info("%d collisions at %d sites in %s", truth.counts.sum(), len(truth.sites), args.data)


def command_report(args: argparse.Namespace) -> None:
    analysis = analyse(args.data)
    write(analysis, args.reports, args.docs)
    for name, frame in (("Schemes", analysis.results), ("Placebo", analysis.placebo)):
        for row in frame[frame["scheme"] == ALL].itertuples():
            print(
                f"{name:<8} {row.method:<16} {row.ratio - 1:+6.1%}  "
                f"({row.low - 1:+.1%} to {row.high - 1:+.1%})"
            )
    log.info("findings written to %s", args.reports / "findings.md")


def command_validate(args: argparse.Namespace) -> None:
    started = time.perf_counter()
    runs = run(args.worlds, World())
    table = summarise(runs)
    args.reports.mkdir(parents=True, exist_ok=True)
    table.round(4).to_csv(args.reports / "validation.csv", index=False)
    charts.validation(runs, args.docs / "validation.png")
    print(table.round(3).to_string(index=False))
    log.info("%d counties in %.0f s", args.worlds, time.perf_counter() - started)


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s", stream=sys.stderr)
    command = {
        "generate": command_generate,
        "report": command_report,
        "validate": command_validate,
    }[args.command]
    try:
        command(args)
    except (DataError, FitError) as error:
        log.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

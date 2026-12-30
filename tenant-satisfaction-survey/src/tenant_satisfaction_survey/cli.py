"""Command line: make the data, analyse it, or test the method in hundreds of worlds."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import pandas as pd

from . import charts, report
from .change import analyse
from .clean import SurveyDataError, load
from .drivers import by_state, gains
from .messy import export
from .places import league
from .planning import required_margin, required_responses
from .study import run, summarise
from .world import Settings, build

log = logging.getLogger("tenant-survey")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tenant-survey", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("generate", help="write the landlord's files")
    make.add_argument("--data", type=Path, default=Path("data"))
    make.add_argument("--seed", type=int, default=Settings.seed)
    look = commands.add_parser("analyse", help="clean, analyse, draw charts, write the findings")
    look.add_argument("--data", type=Path, default=Path("data"))
    look.add_argument("--reports", type=Path, default=Path("reports"))
    test = commands.add_parser("study", help="repeat everything in many made-up worlds")
    test.add_argument("--worlds", type=int, default=200, help="of each of the two kinds")
    test.add_argument("--workers", type=int, default=None)
    test.add_argument("--reports", type=Path, default=Path("reports"))
    size = commands.add_parser("sample-size", help="responses the regulator's rules need")
    size.add_argument("--homes", type=int, required=True)
    size.add_argument("--design-effect", type=float, default=1.0)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)
    try:
        return {"generate": _generate, "analyse": _analyse, "study": _study, "sample-size": _size}[
            args.command
        ](args)
    except (SurveyDataError, FileNotFoundError) as error:
        log.error("Stopped: %s", error)
        return 1


def _generate(args) -> int:
    world = build(Settings(seed=args.seed))
    planted = export(world, args.data)
    # Kept apart from the data: only the charts may show it, never the analysis.
    (args.data / "truth.json").write_text(json.dumps({"change": world.truth["change"]}))
    sizes = [f"{len(x):,}" for x in (world.register, world.repairs, world.responses)]
    log.info("%s homes, %s repairs, %s responses in %s", *sizes, args.data)
    log.info("Faults planted: %s", planted)
    return 0


def _analyse(args) -> int:
    data = load(args.data)
    result = analyse(data)
    table = league(data, result.model)
    lift, states = gains(data, result.model), by_state(data, result.model)
    truth_file, runs_file = args.data / "truth.json", args.reports / "study.csv"
    truth = json.loads(truth_file.read_text())["change"] if truth_file.exists() else None
    runs = pd.read_csv(runs_file) if runs_file.exists() else None
    made = charts.draw(data, result, table, states, runs, truth, args.reports)
    (args.reports / "FINDINGS.md").write_text(
        report.findings(data, result, table, lift, runs), encoding="utf-8"
    )
    print(data.log.to_string(index=False))
    print()
    print(f"As reported        {report.points(result.raw_change)}")
    print(f"Weighted           {report.points(result.weighted_change)}")
    print(f"As if all by phone {report.points(result.adjusted_change)}")
    print(f"Random trial       {report.points(result.trial)} for online against phone")
    if truth is not None:
        print(f"True change        {100 * truth:+.1f} points")
    log.info("%d charts and FINDINGS.md in %s", len(made), args.reports)
    return 0


def _study(args) -> int:
    runs = run(args.worlds, workers=args.workers)
    args.reports.mkdir(parents=True, exist_ok=True)
    runs.round(5).to_csv(args.reports / "study.csv", index=False)
    print(summarise(runs).round(3).to_string())
    return 0


def _size(args) -> int:
    need = required_responses(args.homes, design_effect=args.design_effect)
    print(f"{args.homes:,} homes: {need:,} responses for +/-{required_margin(args.homes):.0%}")
    return 0

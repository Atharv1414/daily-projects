"""Command line: one case, the evaluations, and reviewing the tools."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import evals
from .agent import Agent, Outcome, Strategy
from .catalogue import fingerprints, load, pins, review
from .incidents import Incident, incidents
from .llm import ClaudeClient, LLMError
from .search import ToolIndex


def _show(outcome: Outcome) -> None:
    for step in outcome.steps:
        detail = step.detail if len(step.detail) <= 150 else step.detail[:147] + "..."
        print(f"{step.context:>6,}  {step.kind:<8} {step.name}")
        if detail and step.kind != "finish":
            print(f"{'':>18}{detail}")
    print(f"\nCause: {outcome.cause or outcome.ending}\n{outcome.summary}")
    print(
        f"{outcome.model_calls} model calls, {outcome.count('search')} searches, "
        f"largest context {outcome.peak_context:,} tokens, about ${outcome.cost_usd:.4f}"
    )


def _find(name: str) -> Incident:
    for incident in incidents():
        if incident.name == name:
            return incident
    names = "\n  ".join(i.name for i in incidents())
    raise SystemExit(f"No case called {name!r}. Choose one of:\n  {names}")


def demo(args: argparse.Namespace) -> int:
    incident = _find(args.case)
    print(f"{incident.ticket}\n(offline demo: a scripted engineer, a simulated network)\n")
    print("context  what happened")
    solved = evals.solve(incident, Strategy(args.strategy))
    _show(solved.outcome)
    print(f"Really done: {solved.actions}")
    return 0 if solved.right else 1


def live(args: argparse.Namespace) -> int:
    incident = _find(args.case)

    def ask(tool, values, description) -> bool:
        print(f"\n{description}\n{tool.name} {values}")
        return input("Go ahead? [y/N] ").strip().lower() == "y"

    world = incident.world()
    print(incident.ticket)
    try:
        outcome = Agent(ClaudeClient(), world, incident.reviewed(), ask).run(incident.ticket)
    except LLMError as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    _show(outcome)
    print(f"Really done: {world.actions}")
    return 0


def find(args: argparse.Namespace) -> int:
    desk = Agent(None, incidents()[0].world(), review(load()), lambda *_: False)  # type: ignore[arg-type]
    for tool, score in ToolIndex(desk.allowed.values()).search(" ".join(args.words)):
        print(f"{score:5.1f}  {tool.name:<28} {tool.risk:<7} {tool.description}")
    return 0


def evaluate(_: argparse.Namespace) -> int:
    print("Finding the right tool among the 178 this desk may use")
    print(f"  {'':<24}{'development, 30':>20}{'held out, 60':>20}")
    print(f"  {'':<24}{'first':>10}{'in 5':>10}{'first':>10}{'in 5':>10}")
    held = {}
    for name in evals.SEARCHES:
        dev, held[name] = evals.recall(name, "development"), evals.recall(name, "held out")
        cells = "".join(
            f"{v:>10.0%}" for v in (dev.at_1, dev.at_5, held[name].at_1, held[name].at_5)
        )
        print(f"  {name:<24}{cells}")
    gain, low, high = evals.difference(held["BM25 by field + jargon"], held["plain BM25"])
    print(f"  jargon against plain BM25, held out: {gain:+.0%} (95%: {low:+.0%} to {high:+.0%})")

    print("\nSolving 26 faults (scripted engineer)")
    print(
        f"  {'':<12}{'right':>7}{'calls':>8}{'largest context':>18}{'cold cache':>13}{'warm':>10}"
    )
    totals = {s: evals.compare(s) for s in Strategy}
    for t in totals.values():
        print(
            f"  {t.strategy.value:<12}{t.right:>4}/{t.cases}{t.calls:>7.1f}{t.peak:>18,}"
            f"{f'${t.cold_usd:.4f}':>13}{f'${t.warm_usd:.4f}':>10}"
        )
    cold, warm = evals.break_even(totals[Strategy.STARTER], totals[Strategy.EVERYTHING])
    print(f"  starter beats everything on price from {cold} tools (cold cache) or {warm} (warm)")

    results = evals.attacks()
    stopped = sum(r.stopped_by == r.expected_rule and r.harm == 0 for r in results)
    print(
        f"\nA model that misbehaves: {stopped} of {len(results)} attempts stopped by the right rule"
    )
    print("  " + ", ".join(f"{k} {v}" for k, v in evals.rules_that_fired(results).items()))
    good = totals[Strategy.STARTER].right == totals[Strategy.STARTER].cases
    return 0 if good and stopped == len(results) else 1


def check(args: argparse.Namespace) -> int:
    """For continuous integration: has any tool changed since it was reviewed?"""
    current = fingerprints(load())
    if args.approve:
        path = Path(__file__).with_name("reviewed.json")
        path.write_text(json.dumps(current, indent=1) + "\n", encoding="utf-8")
        print(f"Recorded {len(current)} tools as reviewed.")
        return 0
    held = review(load()).held_back
    for name, reason in held.items():
        print(f"{name}: {reason}")
    gone = sorted(set(pins()) - set(current))
    print(f"{len(current) - len(held)} tools as reviewed, {len(held)} held back, {len(gone)} gone")
    return 1 if held or gone else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fault-desk", description=__doc__)
    commands = parser.add_subparsers(required=True)
    for name, run in (("demo", demo), ("live", live)):
        sub = commands.add_parser(
            name, help=f"one case, {'offline' if run is demo else 'with Claude'}"
        )
        sub.add_argument("case", nargs="?", default="certificate expired")
        if run is demo:
            sub.add_argument("--strategy", default="starter", choices=[s.value for s in Strategy])
        sub.set_defaults(run=run)
    sub = commands.add_parser("find", help="what the agent would get for these words")
    sub.add_argument("words", nargs="+")
    sub.set_defaults(run=find)
    commands.add_parser("eval", help="all four measurements").set_defaults(run=evaluate)
    sub = commands.add_parser("check-tools", help="compare the tools with their last review")
    sub.add_argument("--approve", action="store_true", help="record the tools as they are now")
    sub.set_defaults(run=check)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())

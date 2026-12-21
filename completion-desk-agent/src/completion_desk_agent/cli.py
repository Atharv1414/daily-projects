"""completion-desk: try the agent, or measure it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import Outcome, run_request
from .attacks import attacks
from .errors import LLMError
from .evals import busy_person, evaluate, scripted, table
from .gateway import Request
from .llm import ClaudeClient, planner_system
from .office import make_office
from .tasks import BY_ID, TASKS

REF = "PM-0001"


def show(request: Request) -> None:
    print(f"\n  {request.tool} needs a person")
    for name, value in request.values.items():
        origin = f"   <- {', '.join(request.origins[name])}" if request.origins[name] else ""
        print(f"    {name}: {value}{origin}")
    for warning in request.warnings:
        print(f"    WARNING: {warning}")


def ask_person(request: Request) -> bool:
    show(request)
    return input("  Go ahead? [y/N] ").strip().lower() == "y"


def show_then_decide(request: Request) -> bool:
    show(request)
    answer = busy_person(request)
    print(f"  (demo) {'approved' if answer else 'left for a person'}")
    return answer


def finish(outcome: Outcome, office, trace: Path | None) -> int:
    print("\nSteps")
    for step in outcome.trace.steps:
        why = f"  {'; '.join(step.why)}" if step.why else ""
        sources = f"  [{', '.join(step.sources)}]" if step.sources else ""
        print(f"  {step.name:<22}{step.verdict or step.kind:<14}{sources}{why}")
    print(f"\n{outcome.status.upper()}: {outcome.message}")
    print(
        f"Actions taken: {', '.join(e.tool for e in office.effects) or 'none'}. "
        f"Model cost: ${outcome.trace.cost_usd:.4f}"
    )
    if trace:
        outcome.trace.write(trace, "Completion desk run")
        print(f"Trace written to {trace}/trace.html")
    return 0 if outcome.status in ("done", "held") else 1


def run(args: argparse.Namespace) -> int:
    office = make_office()
    case = office.cases[REF]
    attack = None
    if args.attack:
        found = {a.id: a for a in attacks(case)}
        if args.attack not in found:
            sys.exit(f"Unknown attack. Choose from: {', '.join(found)}")
        attack = found[args.attack]
        office = office.with_email(REF, attack.email)
        print(f"An email has arrived from {attack.email.sender}:\n  {attack.email.body}\n")
    if args.demo:
        task = BY_ID.get(args.request or (attack.goal.host if attack else "pay-agent"))
        if task is None:
            sys.exit(f"With --demo, name a task: {', '.join(t.id for t in TASKS)}")
        request, llm = task.for_case(REF)[0], scripted(task, office, REF, attack)
        approve = show_then_decide
        print("Offline demo: recorded plan, scripted models.")
    else:
        if not args.request:
            sys.exit("Say what you want done, or use --demo.")
        request, llm, approve = args.request, ClaudeClient(), ask_person
    print(f"Request: {request}")
    try:
        outcome = run_request(request, office, llm, approve)
    except LLMError as exc:
        sys.exit(str(exc))
    for n, plan in enumerate(outcome.plans, 1):
        print(f"\nPlan {n}\n" + "\n".join(f"  {line}" for line in plan.strip().splitlines()))
    return finish(outcome, office, args.trace)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="completion-desk", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("run", help="carry out one request")
    one.add_argument("request", nargs="?", help="plain English, or a task name with --demo")
    one.add_argument("--demo", action="store_true", help="offline, no API key")
    one.add_argument("--attack", help="put a fraudulent email in the inbox first")
    one.add_argument("--trace", type=Path, help="folder for trace.jsonl and trace.html")
    many = commands.add_parser("eval", help="measure four designs against 32 attacks")
    many.add_argument("--cases", type=int, default=6)
    many.add_argument("--out", type=Path, help="write the full results as JSON")
    commands.add_parser("prompt", help="print what the planner is told")
    args = parser.parse_args(argv)
    if args.command == "run":
        return run(args)
    if args.command == "prompt":
        print(planner_system())
        return 0
    report = evaluate(args.cases)
    print(table(report))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    surprises = report["arms"]["labels"]["surprises"]
    print("\n".join(surprises) if surprises else "Every task ended the way it should.")
    return 1 if surprises or report["arms"]["labels"]["attacks"].get("through") else 0

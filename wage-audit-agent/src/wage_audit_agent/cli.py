"""Commands: one question offline, every question, the attacks, or a live run."""

from __future__ import annotations

import argparse
import statistics
import sys

from .agent import Agent, ApprovalRequest, Run
from .cases import CASES
from .evals import attack_everything, compare, failures_affordable, run_case
from .llm import ClaudeClient
from .world import fresh

DEMO_CASE = "the three worst sites"


def _indent(text: str, most: int = 30) -> str:
    lines = text.splitlines()
    if len(lines) > most:
        lines = [*lines[:most], f"... {len(lines) - most} more lines"]
    return "\n".join(f"    {line}" for line in lines)


def show(question: str, run: Run) -> None:
    print(f"Question: {question}\n")
    for step in run.steps:
        if step.kind == "program":
            print(f"program\n{_indent(step.sent)}\n  result\n{_indent(step.came_back)}")
        elif step.kind == "calls":
            print(f"{step.sent}\n{_indent(step.came_back[:200])}")
        elif step.kind == "answer":
            print(f"\nAnswer: {step.came_back}")
        else:
            print(f"{step.kind}: {step.sent} -> {step.came_back}")
    if run.status != "answered":
        print(f"\nStopped: {run.why}")
    print(
        f"\n{run.turns} model calls, {run.lookups:,} lookups, {run.tokens_read:,} tokens read, "
        f"about ${run.dollars:.4f}, {run.personal_details_seen} personal details shown to the model"
    )


def ask_person(request: ApprovalRequest) -> bool:
    print("\nArrears waiting for approval")
    for worker, name, month, pence in request.rows:
        print(f"  {worker}  {name:20} {month}  £{pence / 100:>8,.2f}")
    print(f"  Total £{request.total / 100:,.2f}")
    return input("Pay these? Type yes to approve: ").strip().lower() == "yes"


def print_evals() -> bool:
    results = compare()
    print(f"{'':34}{'programs':>28}{'one call at a time':>30}")
    print(f"{'question':34}" + f"{'calls':>8}{'tokens':>10}{'cost':>10}" * 2)
    for i, case in enumerate(CASES):
        line = f"{case.name:34}"
        for design in ("programs", "calls"):
            r = results[design][i]
            mark = "" if r.right else "WRONG "
            line += f"{mark}{r.run.turns:>8}{r.run.tokens_read:>10,}{r.run.dollars:>10.4f}"
        print(line)
    print()
    for design, rows in results.items():
        right = sum(r.right for r in rows)
        cost = sum(r.run.dollars for r in rows)
        largest = max(r.run.largest_context for r in rows)
        seen = sum(r.run.personal_details_seen for r in rows)
        print(
            f"{design:9} {right}/{len(rows)} right, ${cost:.3f} in all, largest context "
            f"{largest:,} tokens, {seen:,} personal details shown to the model"
        )
    print("\nFailed programs each question can afford before single calls are cheaper:")
    for case in CASES:
        most = failures_affordable(case)
        print(f"  {case.name:34}{most if most < 50 else '50 or more':>12}")
    return all(r.right for rows in results.values() for r in rows)


def print_attacks() -> bool:
    results = attack_everything()
    for kind in ("escape", "exhaust", "reveal"):
        rows = [r for r in results if r.attack.kind == kind]
        slowest = max(r.seconds for r in rows)
        stopped = sum(r.stopped for r in rows)
        print(f"{kind:8} {stopped}/{len(rows)} stopped, slowest {slowest:.2f} s")
    for r in results:
        if not r.stopped:
            print(f"  NOT STOPPED {r.attack.name}: {r.shown[:120]}")
    middle = statistics.median(r.seconds for r in results)
    print(f"middle {middle * 1000:.1f} ms")
    return all(r.stopped for r in results)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wage-audit", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="one question, offline")
    demo.add_argument("name", nargs="?", default=DEMO_CASE, choices=[c.name for c in CASES])
    demo.add_argument("--calls", action="store_true", help="one call at a time instead")
    commands.add_parser("eval", help="every question in both designs, offline")
    commands.add_parser("attacks", help="try to break the sandbox")
    live = commands.add_parser("live", help="ask Claude a question of your own")
    live.add_argument("question")
    live.add_argument("--calls", action="store_true")
    args = parser.parse_args(argv)

    if args.command == "demo":
        case = next(c for c in CASES if c.name == args.name)
        print("Offline demo mode: the model is a script.\n")
        show(case.question, run_case(case, "calls" if args.calls else "programs").run)
        return 0
    if args.command == "eval":
        return 0 if print_evals() else 1
    if args.command == "attacks":
        return 0 if print_attacks() else 1
    design = "calls" if args.calls else "programs"
    run = Agent(ClaudeClient(), fresh(), design, ask_person).run(args.question)
    show(args.question, run)
    return 0 if run.status == "answered" else 1


if __name__ == "__main__":
    sys.exit(main())

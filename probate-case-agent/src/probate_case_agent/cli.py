"""probate-agent demo | eval | crash-test | slips | live"""

from __future__ import annotations

import argparse
import sys

from .cases import scenarios
from .errors import LLMError, ProbateError
from .evals import crash_everywhere, evaluate, problems, scripted, try_slips
from .llm import ClaudeClient
from .report import timeline
from .runtime import Mode
from .simulate import CrashPlan, run_case


def _demo(name: str, crash_at: list[int]) -> int:
    scenario = next((s for s in scenarios() if s.name == name), None)
    if scenario is None:
        print("Cases:", *(f"  {s.name}" for s in scenarios()), sep="\n")
        return 2
    plan = CrashPlan(frozenset(crash_at))
    result = run_case(scenario, scripted, plan=plan)
    print(f"Case: {name} (offline demo: a scripted model, a simulated outside world)")
    for where in plan.where:
        print(f"Power cut: {where}")
    print(*timeline(result.journal, result.run_id), sep="\n")
    print(f"\n{result.ending} after {result.days} days, {result.crashes} crashes")
    print("Really happened:", result.world)
    return 0


def _eval(results) -> int:
    failed = 0
    for result, found in results:
        failed += bool(found)
        tax = result.state.tax()
        due = f"£{tax.due:,}" if tax else "unknown"
        verdict = "; ".join(found) or "ok"
        print(
            f"{result.scenario.name:<34}{due:>10}{result.days:>6} days"
            f"{result.model_calls:>5} calls  {verdict}"
        )
    total = len(results)
    cost = sum(r.cost_usd for r, _ in results)
    print(f"\n{total - failed} of {total} cases right, about ${cost:.2f} of model time")
    return 1 if failed else 0


def _crash_test() -> int:
    print(
        f"{'after a crash the agent...':<34}{'crashes':>8}{'no harm':>9}"
        f"{'letters':>9}{'payments':>10}{'applied':>9}{'wrong':>7}"
    )
    ok = True
    for mode in Mode:
        r = crash_everywhere(mode)
        print(
            f"{mode.value:<34}{r.crashes:>8}{r.clean / r.crashes:>9.1%}{r.extra_letters:>9}"
            f"{r.extra_payments:>10}{r.extra_applications:>9}{r.wrong_ending:>7}"
        )
        if r.worst[0]:
            print(f"{'':<34}  worst: £{r.worst[0]:,} paid twice in {r.worst[1]!r}")
        if mode is Mode.DURABLE:
            ok = r.clean == r.crashes
    print("\nletters, payments, applied: how many went out that should not have")
    return 0 if ok else 1


def _slips() -> int:
    reports = try_slips()
    for r in reports:
        verdict = "case still right" if r.right_in_the_end else "CASE WRONG"
        print(f"{r.slip:<36}{r.tried:>4} tried{r.refused:>4} refused   {verdict}")
    return 0 if all(r.refused >= r.tried and r.right_in_the_end for r in reports) else 1


def _live(name: str) -> int:
    scenario = next(s for s in scenarios() if s.name == name)
    result = run_case(scenario, ClaudeClient)
    print(*timeline(result.journal, result.run_id), sep="\n")
    print("\n" + ("; ".join(problems(result)) or "Matches the answer worked out by hand."))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="probate-agent", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    demo = commands.add_parser("demo", help="one case, offline")
    demo.add_argument("case", nargs="?", default="home to the children")
    demo.add_argument("--crash-at", type=int, nargs="*", default=[], metavar="N")
    commands.add_parser("eval", help="26 cases against answers worked out by hand, offline")
    commands.add_parser("crash-test", help="crash at every possible point, three ways, offline")
    commands.add_parser("slips", help="a careless model against the rules, offline")
    live = commands.add_parser("live", help="one case with Claude (needs credentials)")
    live.add_argument("case", nargs="?", default="home to the children")
    args = parser.parse_args(argv)
    try:
        match args.command:
            case "demo":
                return _demo(args.case, args.crash_at)
            case "eval":
                return _eval(evaluate())
            case "crash-test":
                return _crash_test()
            case "slips":
                return _slips()
        return _live(args.case)
    except (LLMError, ProbateError) as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

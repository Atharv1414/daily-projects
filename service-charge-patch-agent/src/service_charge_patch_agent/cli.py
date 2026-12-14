"""Command line: run the agent on a seeded fault, run the eval, or run the repair baseline."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .agent import AgentConfig, PatchAgent, auto_approve, cli_approver
from .baseline import repair
from .evals import run_all, run_case, write_reports
from .faults import FAULTS, get
from .llm import ClaudeClient, ScriptedLLM
from .sandbox import Sandbox
from .scenarios import all_cases, direct, retry, task_for


def _llm(demo: bool, fault_id: str):
    if demo:
        return ScriptedLLM(retry(get(fault_id)) if fault_id == "F03" else direct(get(fault_id)))
    if not os.environ.get("ANTHROPIC_API_KEY") and not os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        print(
            "Live mode needs credentials (ANTHROPIC_API_KEY or `ant auth login`). "
            "Use --demo to run offline.",
            file=sys.stderr,
        )
    return ClaudeClient()


def cmd_run(args: argparse.Namespace) -> int:
    fault = get(args.fault)
    work, repo = Sandbox.create(fault), Sandbox.create(fault)
    try:
        agent = PatchAgent(_llm(args.demo, fault.id), AgentConfig(max_steps=args.max_steps))
        mode = "offline demo mode" if args.demo else f"live: {agent.llm.model}"
        print(f"Fault {fault.id}: {fault.summary}  ({mode})")
        result = agent.run(
            work,
            task_for(fault),
            repo=repo.root,
            approver=auto_approve if args.yes or args.demo else cli_approver,
        )
        for span in result.trace.spans:
            if span.kind == "tool":
                print(
                    f"  step {span.step:>2} {span.name:<14} {'ok ' if span.ok else 'ERR'} "
                    f"{span.ms:7.0f} ms  {span.detail[:90]}"
                )
        tin, tout = result.trace.tokens
        print(f"Outcome: {result.outcome} - {result.reason}")
        print(
            f"Steps {result.steps}, tool calls {result.tool_calls}, tokens {tin:,}/{tout:,}"
            f"{' (estimated)' if args.demo else ''}, cost ${result.trace.cost:.4f}"
        )
        for diff in result.diffs:
            print(diff)
        if result.applied_files:
            print("Applied to repository:", ", ".join(result.applied_files))
        return 0 if result.outcome == "fixed" else 1
    finally:
        work.close()
        repo.close()


def cmd_eval(args: argparse.Namespace) -> int:
    if args.demo:
        results = run_all()
    else:
        cases = [c for c in all_cases() if c.category == "fix"]
        results = [run_case(c, llm=ClaudeClient()) for c in cases]
    summary = write_reports(results, Path(args.out))
    print(json.dumps(summary, indent=2, default=str))
    return 0 if summary["passed"] == summary["cases"] else 1


def cmd_baseline(args: argparse.Namespace) -> int:
    rows = []
    for fault in FAULTS:
        r = repair(fault, budget=args.budget)
        rows.append(r)
        hidden = "pass" if r.fixed_hidden else "FAIL" if r.fixed_visible else "-   "
        print(
            f"{r.fault}  visible={'fixed' if r.fixed_visible else 'no   '}  hidden={hidden}  "
            f"tried={r.candidates_tried:>3}  {fault.summary}"
        )
    vis = sum(r.fixed_visible for r in rows)
    hid = sum(r.fixed_hidden for r in rows)
    print(
        f"\nBaseline repaired {vis}/{len(rows)} on the visible tests; "
        f"{hid}/{len(rows)} also pass the hidden tests "
        f"({vis - hid} overfitted patch{'es' if vis - hid != 1 else ''})."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patch-agent", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="fix one seeded fault")
    run.add_argument("--fault", default="F03", choices=[f.id for f in FAULTS] + ["F07i"])
    run.add_argument(
        "--demo", action="store_true", help="offline: replay a scripted model, no key needed"
    )
    run.add_argument("--yes", action="store_true", help="approve the verified patch without asking")
    run.add_argument("--max-steps", type=int, default=12)
    run.set_defaults(func=cmd_run)
    ev = sub.add_parser("eval", help="run the eval suite")
    ev.add_argument("--demo", action="store_true")
    ev.add_argument("--out", default="reports")
    ev.set_defaults(func=cmd_eval)
    bl = sub.add_parser("baseline", help="mutation-based repair without a model")
    bl.add_argument("--budget", type=int, default=120)
    bl.set_defaults(func=cmd_baseline)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

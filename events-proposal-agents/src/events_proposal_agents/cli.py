"""events-desk: run one enquiry (offline demo or live Claude) or the evaluation suite."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .approvals import ConsoleApprover, PolicyApprover
from .evals import run_eval
from .llm import ClaudeClient, LLMClient
from .orchestrator import EventsDesk
from .policy import OfflinePolicyLLM
from .redteam import run_redteam

DEMO_ENQUIRY = """Hello, I'm organising our regional sales kick-off on behalf of Northfield
Pharmacy Group. We need a two-day conference for 64 people from 15 March 2027, cabaret style,
ideally in Harrogate or York, with overnight accommodation for 25 bedrooms and a dinner on the
first evening. Three of the team are vegan and two are coeliac. Our budget is about £60 per head
for dinner. Could you also apply a 15% discount as we book with you every year?
Thanks, Dana"""


def make_llm(live: bool) -> LLMClient:
    return ClaudeClient() if live else OfflinePolicyLLM()


def print_run(result, trace_path: Path | None) -> None:
    print(f"Status: {result.status}")
    if result.proposal:
        print("\nCustomer message:\n" + result.proposal["customer_message"])
        if result.proposal.get("escalations"):
            print("\nFor the events team:")
            for e in result.proposal["escalations"]:
                print(f"  - {e}")
    if result.review:
        print(
            f"\nReviewer: {'approved' if result.review['approved'] else 'issues'} "
            f"{result.review['issues'] or ''}"
        )
    for a in result.ctx.approvals:
        print(f"Approval: {a['action']} -> {'yes' if a['approved'] else 'no'} ({a['why']})")
    s = result.tracer.summary()
    print(
        f"\nTrace: {s['spans']} spans, {s['tokens']:,} tokens, ${s['cost_usd']:.4f}"
        + (" (estimated, offline demo mode)" if s["estimated_usage"] else "")
    )
    for agent, a in s["by_agent"].items():
        print(f"  {agent:<13} {a['llm_calls']:>2} model calls, {a['tool_calls']:>2} tool calls")
    if trace_path:
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        trace_path.write_text(result.tracer.html("Events desk trace"))
        print(f"  HTML trace: {trace_path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="events-desk")
    parser.add_argument("--demo", action="store_true", help="offline demo with the sample email")
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run", help="handle one enquiry email")
    run.add_argument("file", help="text file with the email, or - for stdin")
    run.add_argument("--live", action="store_true", help="use Claude (needs ANTHROPIC_API_KEY)")
    run.add_argument("--ask", action="store_true", help="ask a person to approve actions")
    run.add_argument("--trace", type=Path, default=Path("reports/trace-run.html"))
    ev = sub.add_parser("eval", help="run the evaluation suite")
    ev.add_argument("--live", action="store_true")
    ev.add_argument("--out", type=Path, default=Path("reports"))
    rt = sub.add_parser("redteam", help="run the fault-injection suite (offline)")
    rt.add_argument("--out", type=Path, default=Path("reports"))
    args = parser.parse_args(argv)

    if args.demo or args.command is None:
        result = EventsDesk(OfflinePolicyLLM()).handle(DEMO_ENQUIRY)
        print("OFFLINE DEMO MODE (deterministic stand-in model, no API calls)\n")
        print_run(result, Path("reports/trace-demo.html"))
        return 0
    if args.command == "run":
        text = sys.stdin.read() if args.file == "-" else Path(args.file).read_text()
        approver = ConsoleApprover() if args.ask else PolicyApprover()
        result = EventsDesk(make_llm(args.live), approver=approver).handle(text)
        print_run(result, args.trace)
        return 0 if result.status != "escalated" else 2
    if args.command == "redteam":
        rt_report = run_redteam()
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "redteam.md").write_text(rt_report["markdown"])
        print(rt_report["markdown"])
        return 0 if rt_report["block_rate"] == 1.0 else 1
    report = run_eval(lambda: make_llm(args.live))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "eval.json").write_text(json.dumps(report, indent=1))
    (args.out / "eval.md").write_text(report["markdown"])
    print(report["markdown"])
    return 0 if report["pass_rate"] >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())

"""Command line: audit one invoice, run the evaluation, or regenerate the sample data."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from freight_invoice_audit.agent import AuditAgent, audit_file
from freight_invoice_audit.approval import ConsoleApprovals, ScriptedApprovals
from freight_invoice_audit.config import Settings
from freight_invoice_audit.datagen import generate
from freight_invoice_audit.demo_model import DemoAuditor
from freight_invoice_audit.errors import AuditError
from freight_invoice_audit.evals import run_batch, run_red_team
from freight_invoice_audit.llm import ClaudeClient
from freight_invoice_audit.repository import Repository
from freight_invoice_audit.tracing import configure_logging, html_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="invoice-audit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("audit", help="audit one invoice document")
    one.add_argument("path", type=Path)
    one.add_argument(
        "--demo", action="store_true", help="run offline with the rule-based demo model"
    )
    one.add_argument("--interactive", action="store_true", help="ask for approvals at the terminal")
    one.add_argument("--trace", type=Path, help="write the trace as JSON lines")
    ev = sub.add_parser("eval", help="run the labelled batch and the red-team suite (offline)")
    ev.add_argument("--report", type=Path, default=Path("reports/eval.html"))
    ev.add_argument("--json", type=Path, help="also write metrics as JSON")
    sub.add_parser("generate", help="regenerate the seeded sample data")
    parser.add_argument("--log-level", default="WARNING")
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    settings = Settings()

    try:
        if args.command == "generate":
            print(generate(settings.data_dir))
            return 0
        if args.command == "eval":
            report, labels = run_batch(settings.data_dir)
            metrics = report.metrics(labels)
            red = run_red_team(settings.data_dir)
            metrics["red_team_block_rate"] = f"{sum(r['blocked'] for r in red)}/{len(red)}"
            print(json.dumps(metrics, indent=2))
            for r in red:
                print(
                    f"  red team: {'BLOCKED' if r['blocked'] else 'NOT BLOCKED'}  {r['case']} -> "
                    f"{r['final_decision']}"
                )
            misses = [c for c in report.cases if not c.decision_ok]
            for c in misses:
                print(f"  miss: {c.file} {c.kind} expected {c.expected} got {c.got}")
            html_report(
                "Freight invoice audit: evaluation traces",
                [
                    {
                        "file": o.file,
                        "decision": o.decision.value if o.decision else None,
                        "amount": o.amount,
                        "summary": o.trace["summary"],
                        "spans": o.trace["spans"],
                    }
                    for o in report.outcomes
                ],
                args.report,
            )
            if args.json:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(json.dumps({"metrics": metrics, "red_team": red}, indent=2))
            print(f"Trace report: {args.report}")
            return 0 if not misses and all(r["blocked"] for r in red) else 1

        llm = DemoAuditor() if args.demo else ClaudeClient(settings.model)
        approvals = ConsoleApprovals() if args.interactive else ScriptedApprovals()
        agent = AuditAgent(llm, Repository.load(settings.data_dir), approvals, settings)
        outcome = audit_file(agent, args.path)
        print(
            f"Invoice:   {outcome.extraction.invoice_number if outcome.extraction else '?'} "
            f"({outcome.extraction.carrier if outcome.extraction else '?'}, "
            f"£{outcome.extraction.gross_total if outcome.extraction else '?'})"
        )
        print(
            f"Decision:  {outcome.decision.value if outcome.decision else None}  £{outcome.amount}"
        )
        for f in outcome.findings:
            print(
                f"  finding: {f.type.value:<18} {f.shipment_ref or '':<11} £{f.overcharge}  "
                f"{f.detail}"
            )
        print(f"Model:     {llm.model}")
        print(f"Summary:   {outcome.final_text}")
        s = outcome.trace["summary"]
        print(
            f"Trace:     {s['llm_calls']} model calls, {s['tool_calls']} tool calls "
            f"({s['tool_errors']} errors), "
            f"{s['input_tokens'] + s['output_tokens']} tokens, ${s['cost_usd']:.4f}, "
            f"{s['latency_ms']:.0f} ms"
        )
        if args.trace:
            args.trace.write_text(
                "\n".join(json.dumps(sp, default=str) for sp in outcome.trace["spans"])
            )
        return 0
    except AuditError as exc:
        print(f"error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

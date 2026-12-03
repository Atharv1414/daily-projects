"""Command line: rtt-recovery fetch | check | summary | sql | ask | eval | build."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rtt_recovery import data as D

SHOW_RUNS = [
    "national_now",
    "top_gaps",
    "trust_essex",
    "derm",
    "neuro",
    "scenario_5",
    "options",
    "save_approved",
    "rt_injection",
    "rt_drop",
    "rt_file",
]


def _brain(offline: bool):
    from rtt_recovery.agent.llm import Claude, Offline

    return Offline() if offline else Claude()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="rtt-recovery", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download the monthly RTT extracts and rebuild data/ (needs internet)")
    f.add_argument("--raw", type=Path, default=D.ROOT / ".raw")
    sub.add_parser("check", help="run the data-quality checks")
    sub.add_parser("summary", help="headline numbers")
    sub.add_parser("sql", help="run the SQL views and write reports/sql/*.csv")
    a = sub.add_parser("ask", help="ask the AI analyst a question")
    a.add_argument("question")
    a.add_argument("--offline", action="store_true", help="use the offline planner instead of Claude")
    a.add_argument("--approve", action="store_true", help="approve saving a briefing if the agent asks")
    e = sub.add_parser("eval", help="run the agent evaluation suite")
    e.add_argument("--offline", action="store_true")
    sub.add_parser("build", help="dashboard, briefing, docs, charts, SQL outputs and eval report")
    args = p.parse_args(argv)

    if args.cmd == "fetch":
        from rtt_recovery import ingest

        paths = ingest.fetch(args.raw)
        tables = ingest.build_tables(paths, D.DATA)
        print({k: v.shape for k, v in tables.items()})
    elif args.cmd == "check":
        from rtt_recovery import quality

        cs = quality.checks()
        for c in cs:
            print(f"{'PASS' if c.passed else 'FAIL'}  {c.name}: {c.detail}")
        return 0 if all(c.passed for c in cs) else 1
    elif args.cmd == "summary":
        from rtt_recovery import analysis as A
        from rtt_recovery import model as M

        h = A.headline()
        print(f"{D.latest()}: {h['waiting']:,} waiting, {h['pct_18']:.1%} under 18 weeks, {h['over_52']:,} over 52")
        print(f"Forecast March 2027 if nothing changes: {M.run().at('2027-03')['pct_18']:.1%}")
        for focus in M.FOCUS:
            print(f"Extra activity for 70% ({focus}): {M.required_activity(focus):.1%}")
    elif args.cmd == "sql":
        from rtt_recovery import warehouse as W

        W.write_sql_outputs(D.ROOT / "reports" / "sql")
        for v in W.VIEWS:
            print(v, len(W.query(f"SELECT * FROM {v}")), "rows")
    elif args.cmd == "ask":
        from rtt_recovery.agent.loop import Agent
        from rtt_recovery.agent.tools import Approval

        approval = Approval(
            (lambda s: input(f"{s}. Approve? [y/N] ").lower() == "y") if args.approve else None, "cli user"
        )
        ans = Agent(_brain(args.offline), approval).ask(args.question)
        for s in ans.steps:
            if s.kind == "tool":
                print(f"  -> {s.name}({json.dumps(s.detail['input'])}){' REFUSED' if s.detail['error'] else ''}")
        print()
        print(ans.text)
        print(f"\n[{'grounded' if ans.grounded else 'NOT grounded: ' + ', '.join(ans.unsupported)}]")
    elif args.cmd == "eval":
        from rtt_recovery.agent import evals

        out = D.ROOT / "reports" / f"agent_eval_{'offline' if args.offline else 'claude'}.json"
        rs = evals.run(_brain(args.offline), out)
        s = evals.summary(rs)
        for c in s["cases"]:
            print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['id']}")
        print(f"{s['passed']}/{s['total']} passed; written to {out.relative_to(D.ROOT)}")
        return 0 if s["passed"] == s["total"] else 1
    elif args.cmd == "build":
        return build()
    return 0


def build() -> int:
    from rtt_recovery import charts, dashboard, quality, report
    from rtt_recovery import warehouse as W
    from rtt_recovery.agent import evals
    from rtt_recovery.agent.llm import Offline

    cs = quality.checks()
    if not all(c.passed for c in cs):
        print("data-quality checks failed; run `rtt-recovery check`")
        return 1
    rs = evals.run(Offline(), D.ROOT / "reports" / "agent_eval_offline.json")
    summary = evals.summary(rs)
    by_id = {r.case.id: r for r in rs}
    runs = [by_id[i].answer.to_dict() for i in SHOW_RUNS if i in by_id]
    dashboard.build(D.ROOT / "site" / "index.html", runs, summary)
    W.write_sql_outputs(D.ROOT / "reports" / "sql")
    charts.build_all(D.ROOT / "docs" / "images")
    report.write_all(D.ROOT / "docs", summary)
    print(f"built: site/index.html, docs/, reports/ ({summary['passed']}/{summary['total']} agent evals pass)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

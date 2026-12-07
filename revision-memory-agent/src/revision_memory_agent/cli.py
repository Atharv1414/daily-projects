"""Command line: offline demo, live session, memory eval, memory inspection and erasure."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from .agent import Coach, SessionResult
from .evals import report
from .llm import ClaudeClient
from .memory import LongTermMemory
from .scenarios import LEARNER, SESSION_1, SESSION_1_AT, SESSION_2, SESSION_2_AT, demo_llm
from .store import Store
from .tools import ApprovalRequest


def _print_session(title: str, messages: list[str], result: SessionResult) -> None:
    print(f"\n=== {title} ===")
    for text, turn in zip(messages, result.turns, strict=False):
        print(f"\nLearner: {text}")
        tools = f"  [tools: {', '.join(turn.tool_calls)}]" if turn.tool_calls else ""
        print(f"Coach:   {turn.reply}{tools}")
    print(f"\n-> {result.stopped}; episode memory #{result.episode_memory_id}")


def _memories(store: Store, learner_id: str) -> None:
    print(f"\nLong-term memory for {learner_id}:")
    for item, _ in store.memories(learner_id, include_superseded=True):
        status = f"superseded by #{item.superseded_by}" if item.superseded_by else "active"
        print(f"  #{item.id:<3} {item.kind.value:<13} {status:<17} {item.text}")


def demo(db: str, trace: Path | None) -> int:
    print("Offline demo mode: model turns are scripted; memory, policy, tools and trace are real.")
    store = Store(db)
    store.upsert_learner(LEARNER)

    approvals: list[str] = []

    def teacher_approves(request: ApprovalRequest) -> bool:
        approvals.append(f"{request.tool} for {request.learner_id}: approved by teacher")
        return True

    coach = Coach(demo_llm(), store, approver=teacher_approves)
    s1 = coach.run_session(LEARNER.id, "s1", SESSION_1, SESSION_1_AT)
    _print_session("Session 1 · Monday 7 December 2026", SESSION_1, s1)
    s2 = coach.run_session(LEARNER.id, "s2", SESSION_2, SESSION_2_AT)
    _print_session("Session 2 · Monday 14 December 2026", SESSION_2, s2)
    for line in approvals:
        print(f"[approval] {line}")
    _memories(store, LEARNER.id)
    print(f"\nSafeguarding escalations on record: {len(store.escalations(LEARNER.id))}")
    schedule = [(r.topic_id, r.due.date().isoformat()) for r in store.reviews(LEARNER.id)]
    print(f"Review schedule: {schedule}")
    summary = coach.tracer.summary()
    print(
        f"Trace: {summary['spans']} spans, ~{summary['tokens']:,} tokens, "
        f"~${summary['cost_usd']:.4f} if run live (estimated), {summary['tool_errors']} tool errors"
    )
    if trace:
        trace.parent.mkdir(parents=True, exist_ok=True)
        trace.write_text(coach.tracer.html("Revision coach: offline demo trace"))
        print(f"Trace written to {trace}")
    return 0


def live(db: str, learner_id: str) -> int:
    store = Store(db)
    if store.learner(learner_id) is None:
        store.upsert_learner(LEARNER)

    def ask(request: ApprovalRequest) -> bool:
        return input(f"Approve {request.tool}? {request.summary} [y/N] ").strip().lower() == "y"

    coach = Coach(ClaudeClient(), store, approver=ask)
    session = f"live-{datetime.now():%Y%m%d%H%M}"
    print("Type a message (empty line to finish).")
    messages = []
    while line := input("> ").strip():
        messages.append(line)
        result = coach.run_session(learner_id, session, [line], datetime.now())
        print(result.turns[-1].reply if result.turns else "")
        if result.handed_off:
            break
    print(json.dumps(coach.tracer.summary(), indent=1))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="revision-coach")
    parser.add_argument("--db", default=":memory:", help="SQLite file (default: in memory)")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo", help="offline two-session demo (no API key)")
    d.add_argument("--trace", type=Path, default=None)
    sub.add_parser("eval", help="write-policy and retrieval evals")
    lv = sub.add_parser("live", help="talk to the coach (needs ANTHROPIC_API_KEY)")
    lv.add_argument("--learner", default=LEARNER.id)
    show = sub.add_parser("memories", help="list what is remembered")
    show.add_argument("learner")
    forget = sub.add_parser("forget", help="erase everything held about a learner")
    forget.add_argument("learner")
    export = sub.add_parser("export", help="subject access request as JSON")
    export.add_argument("learner")
    args = parser.parse_args(argv)

    if args.command == "demo":
        return demo(args.db, args.trace)
    if args.command == "eval":
        print(report())
        return 0
    if args.command == "live":
        return live(args.db, args.learner)
    store = Store(args.db)
    if args.command == "memories":
        _memories(store, args.learner)
    elif args.command == "forget":
        print(LongTermMemory(store).forget_learner(args.learner, datetime.now()))
    elif args.command == "export":
        print(json.dumps(LongTermMemory(store).export(args.learner), indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())

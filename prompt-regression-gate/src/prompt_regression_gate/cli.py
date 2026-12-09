"""`prompt-gate`: run prompt versions, compare them, and run the two studies.

Exit codes: 0 = pass, 1 = the gate failed (a regression), 2 = usage or configuration error.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from . import dataset
from .cassette import Cassette
from .domain import RunResult
from .errors import GateError
from .experiment import judge_agreement, run_benchmark
from .gate import GatePolicy, compare
from .judge import RubricJudge
from .llm import DEFAULT_JUDGE_MODEL, ClaudeClient, LLMClient
from .prompts import PROMPTS_DIR, list_prompts, load_prompt
from .report import agreement_markdown, benchmark_markdown, gate_markdown
from .runner import load_run, run_suite, save_run
from .simulator import PROFILES, SimulatedAssistant

ROOT = Path(__file__).resolve().parents[2]


def _client(args: argparse.Namespace, prompt_name: str) -> tuple[LLMClient, str]:
    if args.live:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise GateError("--live needs ANTHROPIC_API_KEY in the environment")
        return ClaudeClient(), "live"
    if prompt_name not in PROFILES:
        raise GateError(
            f"offline demo has no simulated behaviour for {prompt_name!r} "
            f"(known: {', '.join(PROFILES)}); use --live to run a new prompt on Claude"
        )
    return SimulatedAssistant(dataset.build_cases(), PROFILES[prompt_name]), "demo"


def _run(args: argparse.Namespace, name: str) -> RunResult:
    prompt = load_prompt(name, Path(args.prompts_dir))
    client, mode = _client(args, name)
    cassette = Cassette(Path(args.cassette)) if args.cassette else None
    return run_suite(
        client, prompt, dataset.build_cases(), args.samples, args.workers, cassette, mode
    )


def cmd_cases(args: argparse.Namespace) -> int:
    print(json.dumps(dataset.describe(dataset.build_cases()), indent=2))
    print("prompts:", ", ".join(list_prompts(Path(args.prompts_dir))))
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    run = _run(args, args.prompt)
    out = Path(args.out or f"runs/{args.prompt}.json")
    save_run(run, out)
    rate = sum(s.passed for s in run.samples) / len(run.samples)
    print(f"{run.prompt_name}: {len(run.samples)} samples, {rate:.1%} passing -> {out}")
    return 0


def _gate(args: argparse.Namespace, base: RunResult, cand: RunResult) -> int:
    policy = GatePolicy.from_toml(Path(args.policy))
    report = compare(base, cand, dataset.build_cases(), policy)
    text = gate_markdown(report, base, cand)
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.passed else 1


def cmd_compare(args: argparse.Namespace) -> int:
    return _gate(args, load_run(Path(args.baseline)), load_run(Path(args.candidate)))


def cmd_check(args: argparse.Namespace) -> int:
    """Run both prompts and gate in one go: the command CI calls on a pull request."""
    return _gate(args, _run(args, args.baseline), _run(args, args.candidate))


def cmd_benchmark(args: argparse.Namespace) -> int:
    result = run_benchmark(
        dataset.build_cases(),
        args.benign,
        args.regressed,
        args.samples,
        args.seed,
        progress=(lambda m: print(m, file=sys.stderr)) if args.verbose else None,
    )
    text = benchmark_markdown(result)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(text, encoding="utf-8")
    print(text)
    return 0


def cmd_agreement(args: argparse.Namespace) -> int:
    judge = None
    if args.live:
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise GateError("--live needs ANTHROPIC_API_KEY in the environment")
        judge = RubricJudge(ClaudeClient(os.environ.get("JUDGE_MODEL", DEFAULT_JUDGE_MODEL)))
    result = judge_agreement(dataset.build_cases(), args.size, args.seed, judge)
    text = agreement_markdown(result)
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(text, encoding="utf-8")
    print(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="prompt-gate", description=__doc__)
    p.add_argument("--prompts-dir", default=str(PROMPTS_DIR))
    p.add_argument("--policy", default=str(ROOT / "gate.toml"))
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="command", required=True)

    def model_opts(sp: argparse.ArgumentParser) -> None:
        mode = sp.add_mutually_exclusive_group()
        mode.add_argument("--demo", action="store_true", help="offline simulator (default)")
        mode.add_argument("--live", action="store_true", help="real Claude via ANTHROPIC_API_KEY")
        sp.add_argument("--samples", type=int, default=3)
        sp.add_argument("--workers", type=int, default=4)
        sp.add_argument("--cassette", help="JSON-lines file to record and replay answers")

    sp = sub.add_parser("cases", help="describe the golden case set")
    sp.set_defaults(fn=cmd_cases)

    sp = sub.add_parser("run", help="run one prompt version and save the run")
    sp.add_argument("prompt")
    sp.add_argument("--out")
    model_opts(sp)
    sp.set_defaults(fn=cmd_run)

    sp = sub.add_parser("compare", help="gate two saved runs")
    sp.add_argument("baseline")
    sp.add_argument("candidate")
    sp.add_argument("--report")
    sp.set_defaults(fn=cmd_compare)

    sp = sub.add_parser("check", help="run two prompt versions and gate them")
    sp.add_argument("baseline")
    sp.add_argument("candidate")
    sp.add_argument("--report")
    model_opts(sp)
    sp.set_defaults(fn=cmd_check)

    sp = sub.add_parser("benchmark", help="planted-regression study of the gate itself")
    sp.add_argument("--benign", type=int, default=40)
    sp.add_argument("--regressed", type=int, default=40)
    sp.add_argument("--samples", type=int, default=3)
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--report", default=str(ROOT / "reports" / "benchmark.md"))
    sp.set_defaults(fn=cmd_benchmark)

    sp = sub.add_parser("agreement", help="how well each judge matches reference ratings")
    sp.add_argument("--size", type=int, default=150)
    sp.add_argument("--seed", type=int, default=0)
    sp.add_argument("--live", action="store_true", help="add the Claude rubric judge")
    sp.add_argument("--report", default=str(ROOT / "reports" / "agreement.md"))
    sp.set_defaults(fn=cmd_agreement)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format='{"level": "%(levelname)s", "logger": "%(name)s", "msg": "%(message)s"}',
    )
    try:
        return args.fn(args)
    except GateError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Command line: ``repair-dpo run | charts | log | demo``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .baseline import rules_reply
from .data import build_dataset
from .reviewer import CHECKS, review


def _log_stats() -> None:
    """Profile the reply log and the rules baseline. Needs no PyTorch."""
    ds = build_dataset()
    flawed = sum(bool(e.flaws) for e in ds.train)
    print(
        f"{len(ds.train)} logged replies, {flawed} broke policy ({flawed / len(ds.train):.1%}) and have a supervisor correction"
    )
    counts: dict[str, int] = {}
    for e in ds.train:
        for f in e.flaws:
            counts[f] = counts.get(f, 0) + 1
    for f, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"  {f:<15} {n:>5}")
    for name, reports in (("familiar wording", ds.test_id), ("paraphrased", ds.test_para)):
        reviews = [review(r, rules_reply(r)) for r in reports]
        rates = ", ".join(
            f"{c} {sum(getattr(x, c) for x in reviews) / len(reviews):.0%}" for c in CHECKS
        )
        print(
            f"rules baseline on {name}: pass {sum(x.passed for x in reviews) / len(reviews):.1%} ({rates})"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="repair-dpo", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="train every system, evaluate, write reports/ (needs torch)")
    run.add_argument("--out", type=Path, default=Path("reports"))
    run.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    charts = sub.add_parser("charts", help="rebuild charts from reports/metrics.json")
    charts.add_argument("--out", type=Path, default=Path("reports"))
    sub.add_parser("log", help="profile the reply log and the rules baseline")
    demo = sub.add_parser(
        "demo",
        help="draft replies to a few reports with the trained models (needs torch and a run)",
    )
    demo.add_argument("--artifacts", type=Path, default=Path("artifacts"))
    demo.add_argument("--n", type=int, default=3)
    args = parser.parse_args(argv)

    if args.command == "log":
        _log_stats()
        return 0
    if args.command == "charts":
        from .report import build_all

        for path in build_all(args.out / "metrics.json", args.out):
            print(f"wrote {path}")
        return 0
    try:
        import torch  # noqa: F401
    except ImportError:
        print('PyTorch is needed for this command: pip install -e ".[train]"', file=sys.stderr)
        return 2
    if args.command == "run":
        from .experiment import run as run_experiment
        from .report import build_all

        metrics = run_experiment(args.out, artifacts=args.artifacts)
        build_all(args.out / "metrics.json", args.out)
        print(
            json.dumps(
                {k: v["test_id"]["greedy"]["pass_rate"] for k, v in metrics["results"].items()},
                indent=2,
            )
        )
        return 0
    if args.command == "demo":
        from .experiment import load_models
        from .train import generate

        if not (args.artifacts / "dpo_nll.pt").exists():
            print(
                "No trained models yet: run `repair-dpo run` first (about 8 minutes on a laptop CPU).",
                file=sys.stderr,
            )
            return 1
        tok, models = load_models(args.artifacts)
        reports = [
            r
            for r in build_dataset().test_id
            if r.tone == "angry" or r.issue in ("gas_smell", "no_heating")
        ][: args.n]
        for r in reports:
            print(f"\nREPORT ({r.issue}, {r.month}, policy {r.tier}): {r.text}")
            for name in ("sft_raw", "dpo_nll"):
                reply = generate(models[name], tok, [r.text])[0]
                verdict = review(r, reply)
                print(
                    f"  {name:<8} {'PASS' if verdict.passed else 'FAIL: ' + '; '.join(verdict.notes)}\n           {reply}"
                )
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

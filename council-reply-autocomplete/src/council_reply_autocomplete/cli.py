"""Command line: train, evaluate, demo."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .config import artifacts_dir
from .experiment import MissingArtifacts, demo, evaluate_all, train_models


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="reply-autocomplete", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser(
        "train", help="train target and draft models from scratch (needs the [train] extra)"
    )
    t.add_argument("--steps", type=int, default=1000)
    e = sub.add_parser("evaluate", help="perplexity, autocomplete and decoding-speed benchmarks")
    e.add_argument("--reports", type=Path, default=Path("reports"))
    e.add_argument("--quick", action="store_true", help="fewer replies, for a fast look")
    sub.add_parser(
        "demo", help="complete one held-out reply and show the speculative decoding trace"
    )
    args = parser.parse_args(argv)
    art = artifacts_dir()
    try:
        if args.cmd == "train":
            try:
                import torch  # noqa: F401
            except ImportError:
                print('Training needs PyTorch: pip install -e ".[train]"', file=sys.stderr)
                return 2
            train_models(art, steps=args.steps)
        elif args.cmd == "evaluate":
            m = evaluate_all(
                art,
                args.reports,
                replies_typing=15 if args.quick else 60,
                replies_speed=10 if args.quick else 40,
            )
            print(json.dumps({k: m[k] for k in ("perplexity", "typing", "speed")}, indent=1))
        else:
            print(demo(art))
    except MissingArtifacts as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

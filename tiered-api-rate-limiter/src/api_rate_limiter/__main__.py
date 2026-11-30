"""Command-line interface: ``api-rate-limiter {serve,compare,contention,hash-key,plans}``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import __version__, config, simulation


def _cmd_compare(args: argparse.Namespace) -> int:
    scenarios = {
        "boundary": "Boundary burst: 100 requests either side of a minute boundary",
        "scraper": "Shared key: steady app + scraper bursting 80 requests every 90 s (10 min)",
    }
    chosen = list(scenarios) if args.scenario == "all" else [args.scenario]
    for key in chosen:
        if key == "boundary":
            times = simulation.boundary_burst(args.limit, args.window)
        else:
            times = simulation.scraper_traffic(seed=args.seed)
        results = simulation.compare(times, args.limit, args.window)
        print(f"{scenarios[key]}  [limit {args.limit} per {args.window:g} s, {len(times)} requests]")
        print(simulation.format_table(results, args.limit))
        print()
    return 0


def _cmd_contention(args: argparse.Namespace) -> int:
    total = args.threads * args.requests
    admitted = simulation.contention(
        threads=args.threads, requests_per_thread=args.requests, limit=args.limit
    )
    verdict = "OK" if admitted == args.limit else "OVER-ADMITTED"
    print(
        f"SQLite store, {args.threads} threads x {args.requests} requests = {total} at the same instant, "
        f"limit {args.limit}: admitted {admitted} -> {verdict}"
    )
    return 0 if admitted == args.limit else 1


def _cmd_plans(args: argparse.Namespace) -> int:
    settings = config.load(args.config)
    print("Operation costs: " + ", ".join(f"{op}={c}" for op, c in settings.costs.items()))
    for plan in settings.plans.values():
        print(f"\n{plan.name}")
        for rule in plan.rules:
            a = rule.algorithm
            print(f"  {rule.name:<8} {a.name:<24} {a.limit:>7} per {a.window:g} s")
    return 0


def _cmd_hash_key(args: argparse.Namespace) -> int:
    print(config.hash_key(args.key))
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:  # pragma: no cover - starts a real server
    import uvicorn

    from .api import create_app
    from .storage import MemoryStore, SQLiteStore

    store = SQLiteStore(args.db) if args.db else MemoryStore()
    uvicorn.run(create_app(config.load(args.config), store), host=args.host, port=args.port)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="api-rate-limiter", description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("serve", help="run the rail API behind the rate limiter")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", help="SQLite file to share limits across workers (default: in memory)")
    p.add_argument("--config", help="plans TOML file (default: packaged plans.toml)")
    p.set_defaults(func=_cmd_serve)

    p = sub.add_parser("compare", help="replay synthetic traffic against all five algorithms")
    p.add_argument("--scenario", choices=["boundary", "scraper", "all"], default="all")
    p.add_argument("--limit", type=int, default=100)
    p.add_argument("--window", type=float, default=60.0)
    p.add_argument("--seed", type=int, default=42)
    p.set_defaults(func=_cmd_compare)

    p = sub.add_parser("contention", help="hammer the SQLite store from many threads at once")
    p.add_argument("--threads", type=int, default=8)
    p.add_argument("--requests", type=int, default=50)
    p.add_argument("--limit", type=int, default=100)
    p.set_defaults(func=_cmd_contention)

    p = sub.add_parser("plans", help="show the configured plans and costs")
    p.add_argument("--config")
    p.set_defaults(func=_cmd_plans)

    p = sub.add_parser("hash-key", help="print the SHA-256 hash to put an API key in the config")
    p.add_argument("key")
    p.set_defaults(func=_cmd_hash_key)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())

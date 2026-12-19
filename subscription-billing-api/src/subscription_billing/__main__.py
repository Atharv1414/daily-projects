"""Command line: ``subscription-billing serve`` or ``subscription-billing demo``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``subscription-billing`` command."""
    parser = argparse.ArgumentParser(prog="subscription-billing", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API with uvicorn")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    demo = sub.add_parser("demo", help="simulate six months of billing for a small SaaS company")
    demo.add_argument("--seed", type=int, default=7)
    demo.add_argument("--days", type=int, default=181)
    args = parser.parse_args(argv)

    if args.command == "serve":  # pragma: no cover - starts a server
        import uvicorn

        from .main import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port)
        return 0

    from .demo import render, simulate

    rows, final = simulate(days=args.days, seed=args.seed)
    print(render(rows, final))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

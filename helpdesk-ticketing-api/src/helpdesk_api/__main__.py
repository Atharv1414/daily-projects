"""Command-line entry point: ``helpdesk-api serve | demo | walkthrough``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helpdesk-api", description="Helpdesk Ticketing API")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the API with uvicorn")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)

    demo = commands.add_parser("demo", help="simulate a month on the service desk and print the SLA report")
    demo.add_argument("--seed", type=int, default=7)
    demo.add_argument("--tickets", type=int, default=420)

    commands.add_parser("walkthrough", help="follow one ticket through the HTTP API")

    args = parser.parse_args(argv)
    if args.command == "serve":  # pragma: no cover - starts a server
        import uvicorn

        from .config import Settings
        from .main import create_app

        try:
            settings = Settings.from_env()
        except RuntimeError as exc:
            print(f"helpdesk-api: {exc}")
            return 2
        uvicorn.run(create_app(settings), host=args.host, port=args.port)
    elif args.command == "demo":
        from .simulation import format_report, run_simulation

        print(format_report(run_simulation(seed=args.seed, tickets=args.tickets)))
    else:
        from .walkthrough import run_walkthrough

        print("\n".join(run_walkthrough()))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

"""Commands for running the service and repeating the measurements."""

from __future__ import annotations

import argparse

from .config import Settings
from .db import make_engine, migrate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="hestray", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("seed", help="fill an empty database with invented bookings")
    commands.add_parser("contract", help="record the contract file again")
    measuring = commands.add_parser("measure", help="compare ways of selling the deck")
    measuring.add_argument("--sailings", type=int, default=300)
    args = parser.parse_args(argv)

    if args.command == "serve":
        import uvicorn

        from .app import create_app

        uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False)
    elif args.command == "seed":
        from .seed import seed

        settings = Settings.from_env()
        engine = make_engine(settings.database_url)
        migrate(engine)
        print(f"Added {seed(engine, settings)} bookings")
    elif args.command == "contract":
        from .contract import write_contract

        print(f"Wrote {write_contract()}")
    else:
        from .measure import measure

        for name, row in measure(args.sailings).items():
            print(name)
            for key, value in row.items():
                print(
                    f"  {key:20} {value:,.2f}"
                    if isinstance(value, float)
                    else f"  {key:20} {value:,}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

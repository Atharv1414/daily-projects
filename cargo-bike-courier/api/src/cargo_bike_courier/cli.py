"""Command line: `steepside serve`, `steepside seed`, `steepside contract`, `steepside quote`."""

from __future__ import annotations

import argparse
import json
import sys

from .config import Settings
from .db import make_engine, migrate
from .pricing import quote


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="steepside")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API on :8000 (migrates and seeds first)")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("seed", help="migrate the database and load the demo data")
    sub.add_parser("contract", help="rewrite contract/contract.json")
    q = sub.add_parser("quote", help="price a delivery")
    q.add_argument("pickup")
    q.add_argument("dropoff")
    q.add_argument("--size", default="parcel")
    q.add_argument("--kg", type=int, default=4)
    q.add_argument("--speed", default="scheduled")
    args = parser.parse_args(argv)

    if args.command == "quote":
        print(
            json.dumps(
                quote(args.pickup, args.dropoff, args.size, args.kg, args.speed).to_dict(), indent=2
            )
        )
        return 0
    if args.command == "contract":
        from .contract import write_contract

        path = write_contract()
        print(f"wrote {path}")
        return 0
    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    applied = migrate(engine)
    from .seed import seed

    counts = seed(engine, settings)
    print(f"migrations applied: {applied or 'none'}; seeded: {counts}", file=sys.stderr)
    if args.command == "serve":
        import uvicorn

        from .app import create_app

        uvicorn.run(create_app(settings, engine), host="127.0.0.1", port=args.port)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

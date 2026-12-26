"""wrenfield serve | seed | report | contract"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import clinic, contract, reports
from .booking import LONDON, Desk
from .config import Settings
from .db import make_engine, migrate
from .seed import seed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wrenfield", description="The Wrenfield Hearing diary")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="run the API on port 8000 with a seeded diary")
    commands.add_parser("seed", help="fill the next four weeks with invented visits")
    commands.add_parser("report", help="how well the next four weeks are used")
    write = commands.add_parser("contract", help="write the shared examples")
    write.add_argument("path", type=Path)
    args = parser.parse_args(argv)

    if args.command == "contract":
        args.path.write_text(json.dumps(contract.build(), indent=1) + "\n")
        return 0

    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    migrate(engine)
    desk = Desk(engine, settings, lambda: datetime.now(UTC))
    first = datetime.now(LONDON).date() + timedelta(days=1)
    last = first + timedelta(days=27)
    if args.command == "report":
        names = {f"s{s.id}": s.name for s in clinic.STAFF}
        names |= {f"r{r.id}": r.name for r in clinic.ROOMS}
        print(f"{'':20}{'visits':>8}{'hours':>8}{'stranded gaps':>15}")
        for row in reports.usage(engine, first, last):
            hours = row["quarters"] / 4
            print(
                f"{names[row['resource']]:20}{row['visits']:>8}{hours:>8.1f}{row['stranded']:>15}"
            )
        return 0
    if not reports.trend(engine, first, last):
        print(f"Booked {seed(desk, first)} invented visits.")
    if args.command == "serve":
        import uvicorn

        from .app import create_app

        uvicorn.run(create_app(settings, engine), host="127.0.0.1", port=8000)
    return 0

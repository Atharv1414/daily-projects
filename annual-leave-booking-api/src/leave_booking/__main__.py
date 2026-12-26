"""Command line: ``leave-booking seed | serve | simulate``."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import asdict

from . import services
from .database import make_engine, make_session_factory
from .simulation import build_company, format_report, simulate_year


def seed(database_url: str, year: int) -> dict[str, str]:
    """Create the demo company and return three API keys to try the API with."""
    engine = make_engine(database_url)
    with make_session_factory(engine).begin() as session:
        company = build_company(session, year)
        manager = company.managers["Customer Service"]
        member = next(e for e in company.staff if e.manager_id == manager.id)
        keys = {
            f"hr ({company.hr_lead.name})": services.issue_api_key(session, company.hr_lead),
            f"manager ({manager.name})": services.issue_api_key(session, manager),
            f"employee ({member.name})": services.issue_api_key(session, member),
        }
    engine.dispose()
    return keys


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="leave-booking", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_seed = sub.add_parser("seed", help="create the demo company in a database and print API keys")
    p_seed.add_argument("--db", default="sqlite:///leave.db")
    p_seed.add_argument("--year", type=int, default=2027)

    p_serve = sub.add_parser("serve", help="run the API with uvicorn")
    p_serve.add_argument("--db", default="sqlite:///leave.db")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)

    p_sim = sub.add_parser("simulate", help="simulate a whole leave year in memory and print a report")
    p_sim.add_argument("--year", type=int, default=2027)
    p_sim.add_argument("--seed", type=int, default=42)
    p_sim.add_argument("--json", action="store_true", help="print the report as JSON")

    args = parser.parse_args(argv)
    if args.command == "seed":
        for who, key in seed(args.db, args.year).items():
            print(f"{who:<40} {key}")
        print("Send a key in the X-API-Key header. Keys are shown once; only hashes are stored.")
    elif args.command == "serve":  # pragma: no cover - starts a server
        import uvicorn

        from .api import create_app

        uvicorn.run(create_app(args.db), host=args.host, port=args.port)
    else:
        engine = make_engine("sqlite://")
        with make_session_factory(engine).begin() as session:
            report = simulate_year(session, args.year, args.seed)
        engine.dispose()
        print(json.dumps(asdict(report), indent=2, default=str) if args.json else format_report(report))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

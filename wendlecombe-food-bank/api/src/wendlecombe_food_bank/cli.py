"""Command line: run the API, print seed statistics, or record the shared JSON contract."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .config import DEMO_COORDINATOR_TOKEN, DEMO_VOLUNTEER_TOKEN, Settings

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "examples.json"


def record_contract(path: Path = CONTRACT) -> dict[str, Any]:
    """Calls the seeded in-memory API and writes the responses the web app relies on.

    The web unit tests and browser tests replay this file, and the API's contract test
    regenerates it and checks nothing drifted, so both sides always agree on the shapes.
    """
    from fastapi.testclient import TestClient

    from .app import create_app

    client = TestClient(create_app(Settings(log_level="WARNING")))
    volunteer = {"Authorization": f"Bearer {DEMO_VOLUNTEER_TOKEN}"}
    examples: dict[str, Any] = {}
    for path_ in ("/shelf", "/stats", "/catalogue"):
        examples[path_] = client.get("/api" + path_).json()
    for path_ in (
        "/vouchers/awaiting",
        "/stock?page=1&page_size=25",
        "/stock?expiring_within_days=30&page=1&page_size=25",
    ):
        examples[path_] = client.get("/api" + path_, headers=volunteer).json()
    awaiting = examples["/vouchers/awaiting"]
    ready = next(v for v in awaiting if v["redemptions_in_window"] < 3)
    review = next(v for v in awaiting if v["redemptions_in_window"] >= 3)
    plan_request = {"voucher": ready["code"]}
    plan = client.post("/api/parcels/plan", json=plan_request, headers=volunteer)
    blocked = client.post("/api/parcels/plan", json={"voucher": review["code"]}, headers=volunteer)
    packed = client.post("/api/parcels", json=plan_request, headers=volunteer)
    donation_request = {
        "source": "public",
        "donor": "Drop-in donation",
        "lines": [
            {"sku": "uht-milk", "quantity": 6, "best_before": "2027-02-14"},
            {"sku": "toothpaste", "quantity": 4, "best_before": "2028-06-30"},
            {"sku": "custard", "quantity": 2, "best_before": "2026-06-01"},
        ],
    }
    donation = client.post(
        "/api/donations",
        json=donation_request,
        headers={**volunteer, "Idempotency-Key": "contract-example-1"},
    )
    from .catalogue import parcel_template

    templates = {
        f"{a}-{c}": {line.category.value: line.quantity for line in parcel_template(a, c)}
        for a, c in ((1, 0), (2, 0), (1, 2), (2, 3), (2, 6), (4, 4))
    }
    contract = {
        "templates": templates,
        "tokens": {"volunteer": DEMO_VOLUNTEER_TOKEN, "coordinator": DEMO_COORDINATOR_TOKEN},
        "examples": examples,
        "plan": {"request": plan_request, "response": plan.json()},
        "needs_review": {
            "request": {"voucher": review["code"]},
            "status": blocked.status_code,
            "response": blocked.json(),
        },
        "pack": {"request": plan_request, "status": packed.status_code, "response": packed.json()},
        "donation": {
            "request": donation_request,
            "status": donation.status_code,
            "response": donation.json(),
        },
    }
    path.write_text(json.dumps(contract, indent=1, sort_keys=True) + "\n")
    return contract


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wfb", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API (in memory unless MONGO_URL is set)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("seed-stats", help="seed an in-memory database and print what was made")
    sub.add_parser("export-contract", help="re-record contract/examples.json")
    args = parser.parse_args(argv)

    if args.command == "serve":
        import uvicorn

        from .app import create_app

        uvicorn.run(create_app(Settings.from_env()), host=args.host, port=args.port)
        return 0
    if args.command == "seed-stats":
        from .db import connect, migrate
        from .seed import seed_database

        settings = Settings()
        db = connect(settings)
        migrate(db)
        counts = seed_database(db, settings.seed, settings.current_date())
        json.dump(counts, sys.stdout, indent=1)
        print()
        return 0
    record_contract()
    print(f"wrote {CONTRACT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

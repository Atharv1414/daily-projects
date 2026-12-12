"""Writes contract/contract.json: the map, the tariff, pricing cases with expected results,
and real API responses recorded from a frozen clock.

The web app imports the map and tariff from this file, its unit tests check the JavaScript
pricing and routing against the cases, and the browser tests replay the responses. So the
two halves are tested against the same truth, and tests/test_contract.py fails if anyone
changes the API without regenerating the file.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from .app import create_app
from .config import Settings
from .db import make_engine, migrate
from .network import network_dict
from .pricing import TARIFF, quote
from .seed import SAMPLE_BOOKED, SAMPLE_DELIVERED, SAMPLE_ON_ITS_WAY, seed

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "contract.json"
FROZEN = datetime(2026, 12, 12, 10, 40)  # a Saturday morning
SCHEDULED_DAY = "2026-12-14"

PRICE_CASES: list[dict[str, Any]] = [
    {"pickup": "market", "dropoff": "heights", "size": "parcel", "kg": 4, "speed": "scheduled"},
    {"pickup": "heights", "dropoff": "market", "size": "parcel", "kg": 4, "speed": "scheduled"},
    {"pickup": "station", "dropoff": "castle", "size": "envelope", "kg": 1, "speed": "express"},
    {"pickup": "quay", "dropoff": "park", "size": "crate", "kg": 42, "speed": "same_day"},
    {"pickup": "docks", "dropoff": "retail", "size": "bulky", "kg": 120, "speed": "scheduled"},
    {"pickup": "grange", "dropoff": "docks", "size": "parcel", "kg": 15, "speed": "express"},
    {"pickup": "canal", "dropoff": "heights", "size": "envelope", "kg": 2, "speed": "same_day"},
    {"pickup": "station", "dropoff": "brewery", "size": "parcel", "kg": 1, "speed": "scheduled"},
    {"pickup": "quay", "dropoff": "heights", "size": "crate", "kg": 25, "speed": "scheduled"},
    {"pickup": "brewery", "dropoff": "castle", "size": "bulky", "kg": 61, "speed": "express"},
    {"pickup": "retail", "dropoff": "heights", "size": "parcel", "kg": 6, "speed": "same_day"},
    {"pickup": "station", "dropoff": "market", "size": "envelope", "kg": 1, "speed": "scheduled"},
]

BOOKING = {
    "pickup": "station",
    "dropoff": "heights",
    "size": "parcel",
    "kg": 4,
    "speed": "scheduled",
    "sender_name": "Station Bike Hub",
    "recipient_name": "Nadia P.",
    "notes": "Ring the shop bell, side door",
}


def build_contract() -> dict[str, Any]:
    settings = Settings(
        database_url="sqlite:///:memory:", clock=lambda: FROZEN, log_level="WARNING"
    )
    engine = make_engine(settings.database_url)
    migrate(engine)
    seed(engine, settings)
    client = TestClient(create_app(settings, engine))

    def ok(response: Any) -> Any:
        assert response.status_code < 300, response.text
        return response.json()

    quote_body = {k: BOOKING[k] for k in ("pickup", "dropoff", "size", "kg", "speed")}
    slots = ok(client.get("/api/slots", params={"date": SCHEDULED_DAY, "size": "parcel"}))
    chosen = next(s for s in slots["slots"] if s["open"] and s["remaining"] > 0)
    booking = ok(
        client.post(
            "/api/jobs",
            json=BOOKING | {"slot_id": chosen["id"]},
            headers={"Idempotency-Key": "contract-booking-0001"},
        )
    )
    riders = ok(client.get("/api/riders"))
    aisha = next(r for r in riders if r["name"].startswith("Aisha"))
    tom = next(r for r in riders if r["name"].startswith("Tom"))
    login = ok(client.post("/api/riders/login", json={"rider_id": tom["id"], "pin": "2468"}))
    auth = {"Authorization": f"Bearer {login['token']}"}
    board_before = ok(client.get("/api/board", headers=auth))
    claimed = ok(client.post("/api/board/claim-next", headers=auth))
    picked = ok(
        client.post(f"/api/jobs/{claimed['code']}/advance", json={"to": "picked_up"}, headers=auth)
    )
    board_after = ok(client.get("/api/board", headers=auth))
    bad_login = client.post("/api/riders/login", json={"rider_id": aisha["id"], "pin": "0000"})

    return {
        "generated_at": FROZEN.isoformat(timespec="minutes"),
        "network": network_dict(),
        "tariff": TARIFF,
        "price_cases": [
            case
            | {
                "expected": {
                    "route": quote(**case).route.to_dict(),
                    "shortest_distance_m": quote(**case).shortest.distance_m,
                    "price": quote(**case).price.to_dict(),
                }
            }
            for case in PRICE_CASES
        ],
        "samples": {
            "on_its_way": SAMPLE_ON_ITS_WAY,
            "delivered": SAMPLE_DELIVERED,
            "booked": SAMPLE_BOOKED,
            "demo_pin": "2468",
        },
        "responses": {
            "quote": ok(client.post("/api/quotes", json=quote_body)),
            "slots": slots,
            "booking": booking,
            "track_on_its_way": ok(client.get(f"/api/jobs/{SAMPLE_ON_ITS_WAY}")),
            "track_delivered": ok(client.get(f"/api/jobs/{SAMPLE_DELIVERED}")),
            "track_not_found": client.get("/api/jobs/SS-ZZZZZ0").json(),
            "riders": riders,
            "login": login,
            "login_failed": bad_login.json(),
            "board_before": board_before,
            "claim_next": claimed,
            "advance": picked,
            "board_after": board_after,
            "stats": ok(client.get("/api/stats")),
        },
    }


def write_contract(path: Path = CONTRACT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_contract(), indent=1, sort_keys=True) + "\n")
    return path

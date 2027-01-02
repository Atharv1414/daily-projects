"""The contract: answers recorded from the real API, which the website's tests replay.

An API test fails when the file is out of date, so the two sides can't drift apart unnoticed.
"""

from __future__ import annotations

import json
import random
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from .app import create_app
from .config import Settings
from .db import make_engine, migrate
from .seed import seed

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contract" / "contract.json"
NOW = datetime(2027, 5, 12, 9, 0)  # a Wednesday
FRIDAY = "2027-05-14"
QUIET, FULL = "270513-3", "270523-3"  # FULL has 13 metres free and no room for a lorry


def trip(vehicle: tuple[str, int, int] | None, origin="KIL", destination="HES", passengers=2):
    body: dict[str, Any] = {
        "origin": origin,
        "destination": destination,
        "passengers": passengers,
        "vehicle": None,
    }
    if vehicle:
        body["vehicle"] = dict(zip(("type", "length_cm", "height_cm"), vehicle, strict=True))
    return body


CAR, LORRY = ("car", 450, 165), ("lorry", 1050, 370)
CONTACT = {"name": "Sam Example", "email": "sam@example.org"}


def settings_for(url: str) -> Settings:
    return Settings(
        database_url=url, clock=lambda: NOW, log_level="WARNING", random=random.Random(1)
    )


def build_contract() -> dict[str, Any]:
    settings = settings_for("sqlite://")
    engine = make_engine(settings.database_url)
    migrate(engine)
    seed(engine, settings)
    client = TestClient(create_app(settings, engine))
    out: dict[str, Any] = {}

    def record(name: str, method: str, path: str, status: int = 200, **kwargs) -> Any:
        response = client.request(method, f"/api{path}", **kwargs)
        assert response.status_code == status, (name, response.text)
        out[name] = {
            "method": method,
            "path": path,
            "status": status,
            "request": kwargs.get("json"),
            "response": response.json(),
        }
        return response.json()

    def book(name: str, key: str, **extra) -> dict[str, Any]:
        made = record(
            name, "POST", "/bookings", 201, json=extra | CONTACT, headers={"Idempotency-Key": key}
        )
        return {"json": {"code": made["code"]}, "path": f"/bookings/{made['reference']}"}

    record("ship", "GET", "/ship")
    record("busy", "GET", "/busy")
    assert record("tightest", "GET", "/tightest")["code"] == FULL
    record("friday", "GET", f"/sailings?day={FRIDAY}&origin=KIL&destination=HES")
    record("sunday", "GET", "/sailings?day=2027-05-23&origin=KIL&destination=HES")
    record("friday_back", "GET", f"/sailings?day={FRIDAY}&origin=HSK&destination=KIL")
    record("bad_day", "GET", "/sailings?day=2029-01-01", 422)
    record("fit_car", "POST", f"/sailings/{QUIET}/fit", json=trip(CAR))
    record("fit_lorry", "POST", f"/sailings/{QUIET}/fit", json=trip(LORRY))
    record("fit_foot", "POST", f"/sailings/{QUIET}/fit", json=trip(None))
    record("fit_through", "POST", f"/sailings/{FULL}/fit", json=trip(CAR, destination="HSK"))
    record("fit_tight", "POST", f"/sailings/{FULL}/fit", json=trip(CAR))
    record("fit_moves", "POST", "/sailings/270523-1/fit", json=trip(CAR))
    record("fit_full", "POST", f"/sailings/{FULL}/fit", json=trip(LORRY))
    record("fit_bad_length", "POST", f"/sailings/{QUIET}/fit", 422, json=trip(("car", 900, 165)))
    record("no_sailing", "POST", "/sailings/nope/fit", 404, json=trip(CAR))
    record(
        "book_full", "POST", "/bookings", 409,
        json=trip(LORRY) | {"sailing": FULL} | CONTACT, headers={"Idempotency-Key": "contract-1"},
    )  # fmt: skip
    mine = book("book_car", "contract-2", **trip(CAR), sailing=QUIET, standby=False)
    record("view_car", "POST", f"{mine['path']}/view", json=mine["json"])
    record("wrong_code", "POST", f"{mine['path']}/view", 404, json={"code": "WRONG"})
    waiting = book("book_standby", "contract-3", **trip(LORRY), sailing=FULL, standby=True)
    record("view_standby", "POST", f"{waiting['path']}/view", json=waiting["json"])
    record("cancel_car", "POST", f"{mine['path']}/cancel", json=mine["json"])
    record("view_cancelled", "POST", f"{mine['path']}/view", json=mine["json"])
    return out


def write_contract() -> Path:
    CONTRACT_PATH.parent.mkdir(exist_ok=True)
    CONTRACT_PATH.write_text(json.dumps(build_contract(), indent=1, ensure_ascii=False) + "\n")
    return CONTRACT_PATH

"""Records contract/contract.json: the catalogue, pricing cases with expected results, and
real API responses. The web app's unit tests check their pricing engine against the cases,
and the browser tests replay the responses, so both sides test against the same truth."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any
from unittest import mock

from fastapi.testclient import TestClient

from . import catalogue, quotes
from .app import create_app
from .config import Settings
from .db import make_engine
from .design import Design
from .errors import DesignInvalid
from .pricing import price
from .seed import SAMPLE_REF, seed

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "contract.json"
TODAY = date(2026, 12, 7)
FROZEN = datetime(2026, 12, 7, 9, 30)
NEW_REF = "AJ-N3WQ7E"


def _d(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "shape": "straight",
        "runs": [{"length": 2400, "depth": 620}],
        "timber": "oak",
        "thickness": 40,
        "edge": "square",
        "finish": "oil",
        "cutouts": [],
        "postcode": "S1 2HE",
        "fitting": False,
    }
    base.update(overrides)
    return base


L_RUNS = [{"length": 3200, "depth": 620}, {"length": 2100, "depth": 620}]
U_RUNS = [
    {"length": 3000, "depth": 620},
    {"length": 1800, "depth": 620},
    {"length": 1900, "depth": 620},
]

CASES: list[tuple[str, dict[str, Any]]] = [
    ("straight oak run", _d()),
    (
        "straight run with hob and tap",
        _d(
            cutouts=[
                {"kind": "hob", "piece": 0, "offset": 900},
                {"kind": "tap", "piece": 0, "offset": 1900},
            ]
        ),
    ),
    (
        "L-shape with inset sink",
        _d(shape="l", runs=L_RUNS, cutouts=[{"kind": "sink-inset", "piece": 0, "offset": 1300}]),
    ),
    (
        "U-shape walnut, bullnose, hardwax, courier",
        _d(
            shape="u",
            runs=U_RUNS,
            timber="walnut",
            edge="bullnose",
            finish="hardwax",
            postcode="OX4 1AA",
            cutouts=[
                {"kind": "sink-undermount", "piece": 0, "offset": 1500},
                {"kind": "hob", "piece": 2, "offset": 700},
            ],
        ),
    ),
    (
        "two short runs share one blank",
        _d(shape="l", runs=[{"length": 1900, "depth": 600}, {"length": 2500, "depth": 600}]),
    ),
    (
        "deep island needs a 900 blank",
        _d(
            runs=[{"length": 2200, "depth": 900}],
            timber="iroko",
            thickness=30,
            edge="pencil",
            cutouts=[{"kind": "hob", "piece": 0, "offset": 1100}],
        ),
    ),
    (
        "beech to Scotland",
        _d(timber="beech", postcode="EH1 1YZ", runs=[{"length": 3600, "depth": 600}]),
    ),
    ("fitted locally", _d(shape="l", runs=L_RUNS, fitting=True, postcode="DE4 3AG")),
    (
        "cut-out too close to the end",
        _d(cutouts=[{"kind": "sink-inset", "piece": 0, "offset": 500}]),
    ),
    ("too deep", _d(runs=[{"length": 2400, "depth": 1000}])),
    ("too long for one piece", _d(runs=[{"length": 4100, "depth": 620}])),
    (
        "overlapping cut-outs",
        _d(
            cutouts=[
                {"kind": "hob", "piece": 0, "offset": 800},
                {"kind": "sink-inset", "piece": 0, "offset": 1400},
            ]
        ),
    ),
    (
        "sink in a shallow worktop",
        _d(
            runs=[{"length": 2400, "depth": 500}],
            cutouts=[{"kind": "sink-inset", "piece": 0, "offset": 1200}],
        ),
    ),
    ("fitting outside our area", _d(fitting=True, postcode="OX4 1AA")),
    ("postcode we cannot reach", _d(postcode="BT1 1AA")),
    ("not a postcode", _d(postcode="HELLO")),
    ("L-shape needs two runs", _d(shape="l")),
    (
        "return shorter than the minimum",
        _d(shape="l", runs=[{"length": 2400, "depth": 620}, {"length": 800, "depth": 620}]),
    ),
    ("cut-out on a missing piece", _d(cutouts=[{"kind": "tap", "piece": 1, "offset": 500}])),
]


def pricing_cases() -> list[dict[str, Any]]:
    out = []
    for name, design in CASES:
        try:
            expected: dict[str, Any] = {"ok": True, "price": price(Design.model_validate(design))}
        except DesignInvalid as exc:
            expected = {"ok": False, "problems": [p.as_dict() for p in exc.problems]}
        out.append({"name": name, "design": design, "expected": expected})
    return out


@contextmanager
def frozen() -> Iterator[None]:
    with (
        mock.patch.object(quotes, "_now", lambda: FROZEN),
        mock.patch.object(quotes, "new_ref", lambda: NEW_REF),
    ):
        yield


def record_contract(path: Path = CONTRACT) -> dict[str, Any]:
    settings = Settings(
        database_url="sqlite:///:memory:",
        today=TODAY,
        lead_weeks=2,
        weekly_capacity_tenths=1100,
        log_level="WARNING",
    )
    engine = make_engine(settings.database_url)
    with frozen():
        client = TestClient(create_app(settings, engine))
        seed(engine, settings, TODAY)
        examples: dict[str, Any] = {}
        sample = client.get(f"/api/quotes/{SAMPLE_REF}").json()
        hours = sample["price"]["workshop_hours_tenths"]
        for path_q in [
            "/catalogue",
            f"/quotes/{SAMPLE_REF}",
            "/workshop/weeks?count=12",
            f"/workshop/weeks?count=12&hours_tenths={hours}",
        ]:
            examples[path_q] = client.get("/api" + path_q).json()
        weeks = examples[f"/workshop/weeks?count=12&hours_tenths={hours}"]["weeks"]
        full = next(w["week_start"] for w in weeks if w["offered"] and not w["fits"])
        fits = next(w["week_start"] for w in weeks if w["fits"])
        created = client.post(
            "/api/quotes",
            json={
                "design": CASES[2][1],
                "customer": {"name": "Priya Shah", "email": "priya@example.com"},
            },
        )
        new_hours = created.json()["price"]["workshop_hours_tenths"]
        examples[f"/workshop/weeks?count=12&hours_tenths={new_hours}"] = client.get(
            f"/api/workshop/weeks?count=12&hours_tenths={new_hours}"
        ).json()
        week_full = client.post(
            f"/api/quotes/{SAMPLE_REF}/booking",
            json={"week_start": full},
            headers={"Idempotency-Key": "contract-full-0001"},
        )
        booked = client.post(
            f"/api/quotes/{SAMPLE_REF}/booking",
            json={"week_start": fits},
            headers={"Idempotency-Key": "contract-book-0001"},
        )
        stale = client.put(
            f"/api/quotes/{NEW_REF}", json={"design": CASES[2][1]}, headers={"If-Match": "7"}
        )
        invalid = client.post("/api/price", json=CASES[8][1])
    contract = {
        "today": TODAY.isoformat(),
        "sample_ref": SAMPLE_REF,
        "new_ref": NEW_REF,
        "catalogue": catalogue.as_dict(),
        "pricing_cases": pricing_cases(),
        "examples": examples,
        "create": {"status": created.status_code, "response": created.json()},
        "week_full": {
            "week_start": full,
            "status": week_full.status_code,
            "response": week_full.json(),
        },
        "booking": {"week_start": fits, "status": booked.status_code, "response": booked.json()},
        "stale": {"status": stale.status_code, "response": stale.json()},
        "invalid_price": {"status": invalid.status_code, "response": invalid.json()},
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(contract, indent=1, sort_keys=True) + "\n")
    return contract

"""The shared contract: rules, worked business-case examples and responses recorded from the
real API on the seeded town. The web tests replay these responses, and an API test fails if
the file is out of date, so the two sides cannot drift apart silently.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from fastapi.testclient import TestClient

from . import domain
from .app import create_app
from .config import Settings
from .db import make_engine, migrate
from .seed import SEED_TODAY, seed

CONTRACT_PATH = Path(__file__).resolve().parents[3] / "contract" / "contract.json"

EXAMPLES = [
    # premises, pledged, monthly pence, vouchers pence, build cost pence
    (300, 104, 340_000, 0, 9_000_000),
    (300, 105, 343_300, 0, 9_000_000),
    (120, 60, 198_000, 9_000_000, 23_400_000),
    (80, 10, 33_000, 1_500_000, 19_200_000),
]


def business_case_examples() -> list[dict]:
    out = []
    for premises, pledged, monthly, vouchers, cost in EXAMPLES:
        case = domain.build_case(premises, pledged, monthly, vouchers, cost)
        out.append(
            {
                "input": {
                    "premises": premises,
                    "pledged": pledged,
                    "monthly_pence": monthly,
                    "vouchers_pence": vouchers,
                    "build_cost_pence": cost,
                },
                "expected": {
                    "take_up": case.take_up,
                    "funding": case.funding,
                    "pledged_value_pence": case.pledged_value_pence,
                    "take_up_met": case.take_up_met,
                    "funding_met": case.funding_met,
                    "go": case.go,
                    "pledges_still_needed": case.pledges_still_needed,
                    "value_still_needed_pence": case.value_still_needed_pence,
                },
            }
        )
    return out


def build_contract() -> dict:
    settings = Settings(
        database_url="sqlite://",
        clock=lambda: SEED_TODAY,
        log_level="WARNING",
        code_rng=random.Random(19),
    )
    engine = make_engine(settings.database_url)
    migrate(engine)
    seed(engine, settings)
    client = TestClient(create_app(settings, engine))

    station = client.get("/api/areas/BC-03").json()
    postcode = station["streets"][0]["postcode"]
    lookup = client.get("/api/premises", params={"postcode": postcode}).json()
    free = next(p for p in lookup["premises"] if not p["pledged"] and p["kind"] == "home")
    taken = next(p for p in lookup["premises"] if p["pledged"])
    rural = client.get("/api/areas/BC-05").json()

    responses = {
        "plans": client.get("/api/plans").json(),
        "town": client.get("/api/town").json(),
        "area_station_hill": station,
        "area_upper_brindle": rural,
        "premises_lookup": lookup,
        "street_search": client.get("/api/streets", params={"q": "lane"}).json(),
        "league": client.get("/api/league").json(),
        "timeline": client.get("/api/timeline").json(),
        "schedule_before": client.get("/api/schedule").json(),
        "postcode_unknown": client.get("/api/premises", params={"postcode": "BC9 9ZZ"}).json(),
    }
    body = {
        "premise_id": free["id"],
        "plan": "town-500",
        "name": "Sam Example",
        "email": "sam@example.org",
        "consent": True,
    }
    created = client.post("/api/pledges", json=body, headers={"Idempotency-Key": "contract-0001"})
    responses["pledge_created"] = created.json()
    responses["pledge_duplicate"] = client.post(
        "/api/pledges", json={**body, "premise_id": taken["id"], "email": "b@example.org"}
    ).json()
    responses["pledge_invalid"] = client.post(
        "/api/pledges", json={**body, "email": "not-an-email", "consent": False}
    ).json()
    responses["schedule_after"] = client.get("/api/schedule").json()
    responses["area_station_hill_after"] = client.get("/api/areas/BC-03").json()
    return {
        "today": SEED_TODAY.isoformat(),
        "samples": {"postcode": postcode, "free_premise": free["id"], "taken_premise": taken["id"]},
        "business_case_examples": business_case_examples(),
        "responses": responses,
    }


def render(contract: dict) -> str:
    return json.dumps(contract, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def write_contract(path: Path = CONTRACT_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(build_contract()), encoding="utf-8")
    return path

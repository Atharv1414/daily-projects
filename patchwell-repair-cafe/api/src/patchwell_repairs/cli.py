"""patchwell serve | report | export-contract"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import (
    DEMO_BENCH_TOKEN,
    DEMO_TICKET_REF,
    DEMO_TICKET_TOKEN,
    Settings,
)

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "examples.json"
BOOKING = {
    "session": "2027-01-23",
    "item": "toaster",
    "part": "lever",
    "start": "11:00",
    "name": "Marguerite",
    "note": "It was my gran's",
}


def record() -> dict:
    """Real responses from a freshly seeded API, for the website's tests to replay."""
    from fastapi.testclient import TestClient

    from .app import create_app

    client = TestClient(create_app(Settings(mongo_url=None, log_level="WARNING")))
    bench = {"authorization": f"Bearer {DEMO_BENCH_TOKEN}"}
    code = {"x-ticket-code": DEMO_TICKET_TOKEN}

    def get(path: str, **kwargs) -> dict:
        return client.get(f"/api{path}", **kwargs).json()

    home = get("/home")
    today = home["sessions"][0]["date"]
    items = get("/items")["items"]
    contract = {
        "bench_token": DEMO_BENCH_TOKEN,
        "ticket_code": DEMO_TICKET_TOKEN,
        "home": home,
        "items": {"items": items},
        "times": {
            s["date"]: {i["id"]: get(f"/times?session={s['date']}&item={i['id']}") for i in items}
            for s in home["sessions"]
        },
        "ledger": get("/ledger"),
        "ledger_moth": get("/ledger?q=moth"),
        "ticket": get(f"/bookings/{DEMO_TICKET_REF}", headers=code),
        "ticket_refused": get(f"/bookings/{DEMO_TICKET_REF}", headers={"x-ticket-code": "NO"}),
        "board": get(f"/bench?session={today}", headers=bench),
        "board_refused": get(f"/bench?session={today}"),
    }
    booked = client.post("/api/bookings", json=BOOKING, headers={"idempotency-key": "contract-1"})
    # The ref is random; everything else, code included, follows from the request.
    contract["booking"] = {"request": BOOKING, "response": {**booked.json(), "ref": "PC-2718"}}
    for n in range(10):
        full = client.post(
            "/api/bookings", json=BOOKING, headers={"idempotency-key": f"contract-full-{n}"}
        )
        if full.status_code == 409:
            contract["slot_taken"] = full.json()
            break
    invalid = client.post(
        "/api/bookings",
        json={**BOOKING, "name": " "},
        headers={"idempotency-key": "contract-invalid"},
    )
    contract["invalid"] = invalid.json()
    return contract


def report() -> str:
    from .evaluate import compare_allocation, compare_odds

    lines = ["People served per session (30 benches, 600 simulated sessions)", ""]
    lines.append("bookings   first on the list   least flexible first   best possible")
    for visitors in (20, 25, 30, 40):
        r = compare_allocation(visitors)
        lines.append(
            f"{visitors:8d} {r['first']:19.2f} {r['least_flexible']:22.2f} {r['best']:15.2f}"
        )
    lines += ["", "Predicting the next 20 sessions' repairs (log loss, lower is better)", ""]
    lines.append("history         item rate   raw part rate   shrunk part rate")
    for sessions in (4, 12, 58):
        r = compare_odds(sessions)
        lines.append(
            f"{sessions:3d} sessions {r['item rate']:12.4f} {r['raw part rate']:15.4f} "
            f"{r['shrunk part rate']:18.4f}"
        )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="patchwell")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the API")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("report", help="measure the booking rule and the odds")
    commands.add_parser("export-contract", help="re-record contract/examples.json")
    args = parser.parse_args()
    if args.command == "serve":
        import uvicorn

        uvicorn.run(
            "patchwell_repairs.app:create_app", factory=True, port=args.port, access_log=False
        )
    elif args.command == "report":
        print(report())
    else:
        CONTRACT.write_text(json.dumps(record(), indent=1, ensure_ascii=False) + "\n")
        print(f"Wrote {CONTRACT}")


if __name__ == "__main__":
    main()

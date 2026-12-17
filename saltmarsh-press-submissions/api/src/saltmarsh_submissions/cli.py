"""`saltmarsh serve` runs the API; `saltmarsh export-contract` records the responses the
website's tests replay; `saltmarsh report` prints the calibration findings."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fastapi.testclient import TestClient

from .app import create_app
from .config import (
    DEMO_EDITOR_TOKEN,
    DEMO_READER_TOKEN,
    DEMO_STATUS_TOKEN,
    Settings,
)
from .seed import READERS

CONTRACT = Path(__file__).resolve().parents[3] / "contract" / "examples.json"

SAMPLE_OPENING = " ".join(
    ["The river ran grey and slow past the boatyard, and nobody on the hard looked up."] * 12
)


def sample_submission() -> dict:
    return {
        "window": "spring-2027",
        "title": "The Long Wall",
        "genre": "Literary fiction",
        "words": 84000,
        "pitch": "A sea wall is about to be breached on purpose, and the family whose farm "
        "it protects has a week to decide whether to fight it.",
        "opening": SAMPLE_OPENING,
        "author_name": "Morwenna Hale",
        "email": "morwenna@example.com",
        "consent": True,
    }


def record_contract() -> dict:
    """Responses from a freshly seeded in-memory API. Re-run after changing the API."""
    client = TestClient(create_app(Settings(mongo_url=None, log_level="WARNING")))
    reader = {"Authorization": f"Bearer {DEMO_READER_TOKEN}"}
    editor = {"Authorization": f"Bearer {DEMO_EDITOR_TOKEN}"}
    stats = client.get("/api/stats").json()
    windows = client.get("/api/windows").json()
    demo_ref = next(
        r["_id"]
        for r in client.app.state.db.authors.find({}, {"_id": 1}).sort("_id", 1)
        if client.post(
            "/api/status", json={"ref": r["_id"], "token": DEMO_STATUS_TOKEN}
        ).status_code
        == 200
    )
    submitted = client.post(
        "/api/submissions", json=sample_submission(), headers={"Idempotency-Key": "contract-1"}
    )
    full = client.post("/api/submissions", json=sample_submission())
    queue_before = client.get("/api/queue", headers=reader).json()
    claimed = client.post("/api/queue/claim", headers=reader).json()
    ref = claimed["manuscript"]["ref"]
    read_body = {"scores": {"voice": 4, "premise": 3, "prose": 4, "fit": 5}, "note": "Lovely."}
    read = client.post(f"/api/queue/{ref}/read", json=read_body, headers=reader).json()
    # Status tokens are random by design; the recording keeps a fixed stand-in.
    recorded = {**submitted.json(), "token": "Q4TR-8VHN"}
    return {
        "tokens": {"reader": DEMO_READER_TOKEN, "editor": DEMO_EDITOR_TOKEN},
        "status_demo": {"ref": demo_ref, "token": DEMO_STATUS_TOKEN},
        "stats": stats,
        "windows": windows,
        "submission": {"request": sample_submission(), "response": recorded},
        "duplicate": {"status": full.status_code, "response": full.json()},
        "status": client.post(
            "/api/status", json={"ref": demo_ref, "token": DEMO_STATUS_TOKEN}
        ).json(),
        "me_reader": client.get("/api/me", headers=reader).json(),
        "me_editor": client.get("/api/me", headers=editor).json(),
        "queue": queue_before,
        "claim": claimed,
        "read": {"request": read_body, "response": read},
        "desk": client.get("/api/desk?per_page=8", headers=editor).json(),
        "calibration": client.get("/api/desk/calibration", headers=editor).json(),
        "invalid": client.post(
            "/api/submissions", json={**sample_submission(), "words": 900, "email": "x"}
        ).json(),
    }


def report() -> None:
    client = TestClient(create_app(Settings(mongo_url=None, log_level="WARNING")))
    editor = {"Authorization": f"Bearer {DEMO_EDITOR_TOKEN}"}
    cal = client.get("/api/desk/calibration", headers=editor).json()
    truth = {r.id: r.leniency for r in READERS}
    print(
        f"{'reader':18} {'reads':>5} {'shared':>6} {'mean':>5} {'planted':>8} {'raw est.':>8} "
        f"{'shrunk':>7} {'|gap|':>6} {'r':>6}"
    )
    for r in cal["readers"]:
        corr = "-" if r["correlation"] is None else f"{r['correlation']:.2f}"
        print(
            f"{r['name']:18} {r['reads']:5} {r['shared']:6} {r['mean_total']:5.1f} "
            f"{truth[r['id']]:+8.1f} {r['raw_leniency']:+8.2f} {r['leniency']:+7.2f} "
            f"{r['mean_abs_gap']:6.2f} {corr:>6}"
        )
    a = cal["agreement"]
    h = cal["history"]
    print(
        f"\nFirst two reads, quadratic-weighted kappa: raw {a['raw_kappa']:.3f}, "
        f"calibrated {a['calibrated_kappa']:.3f}"
    )
    print(f"Decided manuscripts: {h['decided']}, full manuscripts requested: {h['requested']}")
    print(
        f"Top {h['requested']} by raw score caught {h['raw_hits']}; "
        f"by calibrated score {h['calibrated_hits']} ({h['changed_places']} places change)"
    )
    desk = client.get("/api/desk?per_page=50", headers=editor).json()
    moved = [i for i in desk["items"] if abs(i["rank"] - i["raw_rank"]) >= 5]
    print(
        f"\nShortlist now: {desk['total']} manuscripts with the editor; "
        f"{len(moved)} of the top 50 move five or more places once readers are calibrated"
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="saltmarsh")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API (in memory unless MONGO_URL is set)")
    serve.add_argument("--port", type=int, default=8000)
    sub.add_parser("export-contract", help="re-record contract/examples.json")
    sub.add_parser("report", help="print the reader calibration findings")
    args = parser.parse_args(argv)
    if args.command == "serve":
        import uvicorn

        uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
    elif args.command == "export-contract":
        CONTRACT.write_text(json.dumps(record_contract(), indent=1, default=str) + "\n")
        print(f"wrote {CONTRACT}")
    else:
        report()


if __name__ == "__main__":
    main()

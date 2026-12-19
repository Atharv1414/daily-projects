"""Command line: ``brindlecombe serve | seed | contract | bench``."""

from __future__ import annotations

import argparse
import json
import random
import statistics
import time

from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="brindlecombe")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the API with uvicorn (seeds an empty database)")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--host", default="127.0.0.1")
    sub.add_parser("seed", help="migrate and seed the database in DATABASE_URL")
    sub.add_parser("contract", help="rewrite ../contract/contract.json from the real API")
    sub.add_parser("bench", help="time the main endpoints on the seeded town")
    args = parser.parse_args(argv)

    if args.command == "contract":
        from .contract import write_contract

        print(f"wrote {write_contract()}")
        return 0

    settings = Settings.from_env()
    from .db import make_engine, migrate
    from .seed import seed

    engine = make_engine(settings.database_url)
    migrate(engine)
    if args.command == "seed":
        print(json.dumps(seed(engine, settings)))
        return 0
    if args.command == "serve":
        import uvicorn

        from .app import create_app

        seed(engine, settings)
        uvicorn.run(create_app(settings, engine), host=args.host, port=args.port)
        return 0
    return bench(settings)


def bench(settings: Settings) -> int:
    from fastapi.testclient import TestClient

    from .app import create_app
    from .db import make_engine, migrate
    from .seed import SEED_TODAY, seed

    settings.database_url = (
        settings.database_url if "mysql" in settings.database_url else "sqlite://"
    )
    settings.clock = lambda: SEED_TODAY
    settings.pledges_per_minute = 10_000
    settings.log_level = "WARNING"
    engine = make_engine(settings.database_url)
    migrate(engine)
    seed(engine, settings)
    client = TestClient(create_app(settings, engine))
    town = client.get("/api/town").json()
    postcode = client.get("/api/areas/BC-04").json()["streets"][0]["postcode"]
    free = [
        p["id"]
        for code in ("BC-04", "BC-07")
        for s in client.get(f"/api/areas/{code}").json()["streets"]
        for p in client.get("/api/premises", params={"postcode": s["postcode"]}).json()["premises"]
        if not p["pledged"]
    ]
    random.Random(1).shuffle(free)
    targets = {
        "GET /api/town": lambda: client.get("/api/town"),
        "GET /api/areas/BC-04": lambda: client.get("/api/areas/BC-04"),
        "GET /api/premises": lambda: client.get("/api/premises", params={"postcode": postcode}),
        "GET /api/league": lambda: client.get("/api/league"),
        "GET /api/timeline": lambda: client.get("/api/timeline"),
    }
    print(
        f"engine: {engine.dialect.name}, premises: {town['premises']}, pledges: {town['pledged']}"
    )
    for name, call in targets.items():
        times = []
        for _ in range(60):
            t = time.perf_counter()
            assert call().status_code == 200
            times.append((time.perf_counter() - t) * 1000)
        print(
            f"{name:24s} p50 {statistics.median(times):6.2f} ms   p95 {sorted(times)[56]:6.2f} ms"
        )
    times = []
    for i, pid in enumerate(free[:150]):
        body = {
            "premise_id": pid,
            "plan": "town-500",
            "name": "Bench Person",
            "email": f"bench{i}@example.org",
            "consent": True,
        }
        t = time.perf_counter()
        assert client.post("/api/pledges", json=body).status_code == 201
        times.append((time.perf_counter() - t) * 1000)
    print(
        f"{'POST /api/pledges':24s} p50 {statistics.median(times):6.2f} ms   "
        f"p95 {sorted(times)[int(len(times) * 0.95)]:6.2f} ms"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())

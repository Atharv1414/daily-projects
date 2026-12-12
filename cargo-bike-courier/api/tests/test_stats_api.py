from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select

from cargo_bike_courier.contract import CONTRACT, build_contract
from cargo_bike_courier.db import jobs, migrate, riders, slots
from cargo_bike_courier.seed import SAMPLE_DELIVERED, SAMPLE_ON_ITS_WAY
from cargo_bike_courier.stats import co_op_stats


def _delivered(engine):
    with engine.connect() as conn:
        return conn.execute(
            select(jobs, slots.c.ends_at, riders.c.name)
            .join(slots, slots.c.id == jobs.c.slot_id)
            .join(riders, riders.c.id == jobs.c.rider_id)
            .where(jobs.c.status == "delivered")
        ).all()


def test_stats_match_a_plain_python_recount(seeded, settings, clock):
    result = co_op_stats(seeded, settings)
    rows = _delivered(seeded)
    until = datetime.combine(clock.now.date() + timedelta(days=1), datetime.min.time())
    week = [r for r in rows if until - timedelta(days=7) <= r.delivered_at < until]

    counts = Counter(r.name for r in week)
    for entry in result["leaderboard"]:
        assert entry["deliveries"] == counts.get(entry["name"], 0)
    # RANK(): ties share a position and the next position skips.
    ordered = sorted(counts.values(), reverse=True)
    top = result["leaderboard"][0]
    assert top["position"] == 1 and top["deliveries"] == ordered[0]

    per_day = defaultdict(list)
    for r in rows:
        if until - timedelta(days=28) <= r.delivered_at < until:
            per_day[r.delivered_at.date()].append(r)
    days = sorted(per_day)
    assert [d["day"] for d in result["daily"]] == [d.isoformat() for d in days]
    for i, entry in enumerate(result["daily"]):
        window = [len(per_day[d]) for d in days[max(0, i - 6) : i + 1]]
        assert entry["deliveries_avg7"] == round(sum(window) / len(window), 2)
        running = sum(r.co2e_g for d in days[: i + 1] for r in per_day[d])
        assert entry["co2e_running_g"] == running
    on_time = sum(1 for d in days for r in per_day[d] if r.delivered_at <= r.ends_at)
    assert result["on_time_rate"] == round(on_time / sum(len(v) for v in per_day.values()), 4)

    gaps = []
    by_rider_day = defaultdict(list)
    for r in week:
        by_rider_day[(r.rider_id, r.delivered_at.date())].append(r.delivered_at)
    for times in by_rider_day.values():
        times.sort()
        gaps += [(b - a).total_seconds() / 60 for a, b in zip(times, times[1:], strict=False)]
    assert result["median_minutes_between_drops"] == round(statistics.median(gaps), 1)
    assert result["totals"]["deliveries"] == len(rows)


def test_migrations_are_idempotent(seeded):
    assert migrate(seeded) == []


def test_quote_endpoint_and_validation(client):
    ok = client.post(
        "/api/quotes",
        json={"pickup": "station", "dropoff": "brewery", "size": "parcel", "kg": 2},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["route"]["distance_m"] > body["shortest"]["distance_m"]
    bad = client.post(
        "/api/quotes", json={"pickup": "station", "dropoff": "moon", "size": "parcel", "kg": 2}
    )
    assert bad.status_code == 422 and bad.json()["error"] == "unknown_place"
    extra = client.post("/api/quotes", json={"pickup": "a", "dropoff": "b", "size": "x", "kg": 2})
    assert extra.status_code == 422


def test_booking_over_http_needs_an_idempotency_key(client):
    slots_body = client.get("/api/slots", params={"date": "2026-12-14", "size": "parcel"}).json()
    slot = next(s for s in slots_body["slots"] if s["open"])
    payload = {
        "pickup": "quay",
        "dropoff": "uni",
        "size": "envelope",
        "kg": 1,
        "speed": "scheduled",
        "slot_id": slot["id"],
        "sender_name": "Quay Street Books",
        "recipient_name": "Sam T.",
    }
    assert client.post("/api/jobs", json=payload).status_code == 400
    first = client.post("/api/jobs", json=payload, headers={"Idempotency-Key": "http-key-01"})
    again = client.post("/api/jobs", json=payload, headers={"Idempotency-Key": "http-key-01"})
    assert first.status_code == 201 and again.status_code == 200
    assert first.json()["code"] == again.json()["code"]
    assert first.headers["X-Request-ID"]


def test_tracking_samples(client):
    moving = client.get(f"/api/jobs/{SAMPLE_ON_ITS_WAY.lower()}").json()
    assert moving["status"] == "picked_up" and moving["rider"] == "Aisha"
    assert client.get(f"/api/jobs/{SAMPLE_DELIVERED}").json()["delivered_at"]
    assert client.get("/api/jobs/SS-ZZZZZ1").status_code == 404


def test_rider_auth_and_lockout(client, rider_auth):
    assert client.get("/api/board").status_code == 401
    assert client.get("/api/board", headers={"Authorization": "Bearer nope"}).status_code == 401
    board = client.get("/api/board", headers=rider_auth("Tom")).json()
    assert board["rider"]["name"] == "Tom Brierley"
    assert all(job["bike"] != "trike" for job in board["open"])
    rider = client.get("/api/riders").json()[0]["id"]
    for _ in range(5):
        r = client.post("/api/riders/login", json={"rider_id": rider, "pin": "0000"})
        assert r.status_code == 401
    locked = client.post("/api/riders/login", json={"rider_id": rider, "pin": "2468"})
    assert locked.status_code == 429


def test_claim_and_advance_over_http(client, rider_auth):
    auth = rider_auth("Kofi")
    job = client.post("/api/board/claim-next", headers=auth).json()
    assert job["status"] == "claimed"
    moved = client.post(f"/api/jobs/{job['code']}/advance", json={"to": "picked_up"}, headers=auth)
    assert moved.json()["status"] == "picked_up"
    wrong = client.post(f"/api/jobs/{job['code']}/advance", json={"to": "picked_up"}, headers=auth)
    assert wrong.status_code == 409


def test_health_and_metrics(client):
    assert client.get("/api/health").json()["status"] == "ok"
    client.get("/api/stats")
    assert client.get("/api/metrics").json()["requests"]["GET /api/stats"] == 1


def test_contract_file_is_up_to_date():
    on_disk = json.loads(CONTRACT.read_text())
    fresh = json.loads(json.dumps(build_contract(), sort_keys=True))
    # Booking and tracking codes are random by design; compare everything else.
    for key in ("network", "tariff", "price_cases", "samples"):
        assert on_disk[key] == fresh[key], f"contract.{key} is stale: run `steepside contract`"
    assert set(on_disk["responses"]) == set(fresh["responses"])
    assert on_disk["responses"]["stats"] == fresh["responses"]["stats"]

from __future__ import annotations

from worktop_designer.contract import CASES, SAMPLE_REF
from worktop_designer.db import migrate

L_DESIGN = CASES[2][1]
CUSTOMER = {"name": "Priya Shah", "email": "priya@example.com"}


def create(client, design=L_DESIGN):
    r = client.post("/api/quotes", json={"design": design, "customer": CUSTOMER})
    assert r.status_code == 201, r.text
    return r.json()


def offered_weeks(client, hours=0):
    weeks = client.get(f"/api/workshop/weeks?count=12&hours_tenths={hours}").json()["weeks"]
    return weeks


def test_health_reports_database(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["database"] in {"sqlite", "mysql"}


def test_create_and_fetch_quote(client):
    q = create(client)
    assert q["ref"].startswith("AJ-") and len(q["ref"]) == 9
    assert q["revision"] == 1 and q["status"] == "draft"
    fetched = client.get(f"/api/quotes/{q['ref'].lower()}").json()
    assert fetched["price"]["total_pence"] == q["price"]["total_pence"]
    assert "email" not in fetched["customer"]  # never echoed back


def test_revision_needs_the_current_revision_number(client):
    q = create(client)
    edited = {**L_DESIGN, "edge": "pencil"}
    ok = client.put(
        f"/api/quotes/{q['ref']}",
        json={"design": edited, "note": "pencil edge"},
        headers={"If-Match": '"1"'},
    )
    assert ok.status_code == 200
    assert ok.json()["revision"] == 2
    assert [h["revision"] for h in ok.json()["history"]] == [1, 2]
    stale = client.put(
        f"/api/quotes/{q['ref']}", json={"design": L_DESIGN}, headers={"If-Match": "1"}
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "stale_revision"
    assert stale.json()["error"]["details"] == {"current_revision": 2}


def test_booking_reserves_hours_and_locks_the_quote(client):
    sample = client.get(f"/api/quotes/{SAMPLE_REF}").json()
    hours = sample["price"]["workshop_hours_tenths"]
    week = next(w for w in offered_weeks(client, hours) if w["fits"])
    r = client.post(
        f"/api/quotes/{SAMPLE_REF}/booking",
        json={"week_start": week["week_start"]},
        headers={"Idempotency-Key": "book-0001-abc"},
    )
    assert r.status_code == 201
    assert r.json()["status"] == "booked"
    after = next(w for w in offered_weeks(client) if w["week_start"] == week["week_start"])
    assert after["booked_tenths"] == week["booked_tenths"] + hours
    locked = client.put(
        f"/api/quotes/{SAMPLE_REF}",
        json={"design": L_DESIGN},
        headers={"If-Match": str(sample["revision"])},
    )
    assert locked.status_code == 409
    assert locked.json()["error"]["code"] == "quote_locked"


def test_booking_is_idempotent(client):
    weeks = offered_weeks(client, 200)
    week = next(w for w in weeks if w["fits"])["week_start"]
    headers = {"Idempotency-Key": "retry-me-0001"}
    first = client.post(
        f"/api/quotes/{SAMPLE_REF}/booking", json={"week_start": week}, headers=headers
    )
    again = client.post(
        f"/api/quotes/{SAMPLE_REF}/booking", json={"week_start": week}, headers=headers
    )
    assert (first.status_code, again.status_code) == (201, 200)
    assert again.json()["replayed"] is True
    booked = [w for w in offered_weeks(client) if w["week_start"] == week][0]["booked_tenths"]
    other = create(client)
    clash = client.post(
        f"/api/quotes/{other['ref']}/booking", json={"week_start": week}, headers=headers
    )
    assert clash.json()["error"]["code"] == "idempotency_conflict"
    assert [w for w in offered_weeks(client) if w["week_start"] == week][0][
        "booked_tenths"
    ] == booked


def test_full_early_and_unknown_weeks_are_refused(client):
    weeks = offered_weeks(client, 137)
    full = next(w for w in weeks if w["offered"] and not w["fits"])["week_start"]
    early = weeks[0]["week_start"]
    for week, code in [
        (full, "week_full"),
        (early, "week_not_offered"),
        ("2030-01-07", "week_not_offered"),
    ]:
        r = client.post(
            f"/api/quotes/{SAMPLE_REF}/booking",
            json={"week_start": week},
            headers={"Idempotency-Key": f"try-{week}"},
        )
        assert r.status_code == 409, week
        assert r.json()["error"]["code"] == code
    # a refused booking leaves the quote editable
    assert client.get(f"/api/quotes/{SAMPLE_REF}").json()["status"] == "draft"


def test_weeks_report_uses_window_functions_correctly(client):
    report = client.get("/api/workshop/weeks?count=8&hours_tenths=137").json()
    assert report["today"] == "2026-12-07"
    assert report["earliest_offered"] == "2026-12-28"
    weeks = report["weeks"]
    running = 0
    for i, w in enumerate(weeks):
        running += w["booked_tenths"]
        assert w["cumulative_booked_tenths"] == running
        window = [x["booked_tenths"] for x in weeks[max(0, i - 3) : i + 1]]
        assert abs(w["rolling_avg_booked_tenths"] - sum(window) / len(window)) <= 0.5
        assert w["free_tenths"] == w["capacity_tenths"] - w["booked_tenths"]
    assert report["first_fit"] == next(w["week_start"] for w in weeks if w["fits"])


def test_invalid_design_and_request_errors_share_one_envelope(client):
    bad_design = client.post("/api/price", json=CASES[8][1])
    assert bad_design.status_code == 422
    assert bad_design.json()["error"]["code"] == "design_invalid"
    assert bad_design.json()["error"]["details"][0]["code"] == "cutout_too_close_to_end"
    bad_request = client.post(
        "/api/quotes", json={"design": L_DESIGN, "customer": {"name": "", "email": "nope"}}
    )
    assert bad_request.status_code == 422
    assert bad_request.json()["error"]["code"] == "invalid_request"
    assert {d["field"] for d in bad_request.json()["error"]["details"]} == {
        "customer.name",
        "customer.email",
    }
    missing = client.get("/api/quotes/AJ-NOPE99")
    assert missing.status_code == 404
    no_key = client.post(f"/api/quotes/{SAMPLE_REF}/booking", json={"week_start": "2027-01-04"})
    assert no_key.status_code == 422
    bad_match = client.put(
        f"/api/quotes/{SAMPLE_REF}", json={"design": L_DESIGN}, headers={"If-Match": "latest"}
    )
    assert bad_match.status_code == 400


def test_recent_quotes_and_request_ids(client):
    create(client)
    r = client.get("/api/workshop/quotes?status=draft&limit=5", headers={"x-request-id": "abc"})
    assert r.headers["x-request-id"] == "abc"
    refs = [q["ref"] for q in r.json()]
    assert SAMPLE_REF in refs and len(refs) == 2


def test_migrations_are_idempotent(seeded):
    assert migrate(seeded) == []

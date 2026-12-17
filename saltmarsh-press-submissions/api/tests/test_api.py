"""The HTTP API end to end on the seeded in-memory database."""

import json
from datetime import timedelta

from saltmarsh_submissions.cli import CONTRACT, record_contract
from saltmarsh_submissions.config import DEMO_STATUS_TOKEN

from .conftest import EDITOR, READER, SCORES, SECOND


def test_contract_is_up_to_date():
    """The website's tests replay contract/examples.json; it must match the real API."""
    assert json.loads(CONTRACT.read_text()) == json.loads(
        json.dumps(record_contract(), default=str)
    )


def test_stats_describe_the_open_window(client):
    stats = client.get("/api/stats").json()
    assert stats["window"]["id"] == "spring-2027"
    assert stats["window"]["state"] == "open"
    assert stats["window"]["remaining"] == stats["window"]["cap"] - stats["window"]["received"]
    assert sum(g["count"] for g in stats["genres"]) == stats["window"]["received"]
    assert 0 < stats["within_twelve_weeks"] <= 1


def test_submit_then_check_status_then_withdraw(fresh, submission):
    created = fresh.post("/api/submissions", json=submission)
    assert created.status_code == 201
    body = created.json()
    assert body["ref"].startswith("SPRING-")
    assert len(body["token"]) == 9
    window = next(w for w in fresh.get("/api/windows").json() if w["id"] == "spring-2027")
    assert window["received"] == 177
    status = fresh.post("/api/status", json={"ref": body["ref"], "token": body["token"]}).json()
    assert status["status"]["label"] == "Received"
    gone = fresh.post("/api/withdraw", json={"ref": body["ref"], "token": body["token"]}).json()
    assert gone["status"]["label"] == "Withdrawn"
    again = fresh.post("/api/withdraw", json={"ref": body["ref"], "token": body["token"]})
    assert again.status_code == 409


def test_idempotency_key_replays_instead_of_taking_another_place(fresh, submission):
    headers = {"Idempotency-Key": "abc-123"}
    first = fresh.post("/api/submissions", json=submission, headers=headers)
    second = fresh.post("/api/submissions", json=submission, headers=headers)
    assert (first.status_code, second.status_code) == (201, 200)
    assert first.json() == second.json()
    window = next(w for w in fresh.get("/api/windows").json() if w["id"] == "spring-2027")
    assert window["received"] == 177


def test_same_book_twice_is_refused_and_frees_nothing(fresh, submission):
    assert fresh.post("/api/submissions", json=submission).status_code == 201
    again = fresh.post("/api/submissions", json={**submission, "title": "  the LONG wall! "})
    assert again.status_code == 409
    window = next(w for w in fresh.get("/api/windows").json() if w["id"] == "spring-2027")
    assert window["received"] == 177


def test_validation_errors_are_field_level_and_friendly(client, submission):
    bad = {**submission, "words": 900, "email": "nope", "consent": False, "pitch": "Short."}
    r = client.post("/api/submissions", json=bad)
    assert r.status_code == 422
    fields = {d["field"] for d in r.json()["error"]["details"]}
    assert fields == {"words", "email", "consent", "pitch"}
    assert all("Value error" not in d["message"] for d in r.json()["error"]["details"])


def test_closed_upcoming_and_full_windows(fresh, submission):
    closed = fresh.post("/api/submissions", json={**submission, "window": "autumn-2026"})
    upcoming = fresh.post("/api/submissions", json={**submission, "window": "autumn-2027"})
    unknown = fresh.post("/api/submissions", json={**submission, "window": "winter"})
    assert closed.json()["error"]["code"] == "window_closed"
    assert upcoming.json()["error"]["code"] == "window_closed"
    assert unknown.status_code == 404
    db = fresh.app.state.db
    db.windows.update_one({"_id": "spring-2027"}, {"$set": {"room": 0}})
    full = fresh.post("/api/submissions", json=submission)
    assert full.json()["error"]["code"] == "window_full"


def test_wrong_genre_is_explained(fresh, submission):
    r = fresh.post("/api/submissions", json={**submission, "genre": "Poetry"})
    assert r.status_code == 400
    assert r.json()["error"]["details"][0]["field"] == "genre"


def test_status_needs_the_matching_token(client):
    contract = json.loads(CONTRACT.read_text())
    ref = contract["status_demo"]["ref"]
    ok = client.post("/api/status", json={"ref": ref, "token": DEMO_STATUS_TOKEN})
    assert ok.status_code == 200
    assert ok.json()["status"]["label"] == "Full manuscript requested"
    labels = [t["label"] for t in ok.json()["timeline"]]
    assert labels == ["Received", "Being read", "With an editor", "Full manuscript requested"]
    wrong = client.post("/api/status", json={"ref": ref, "token": "AAAA-BBBB"})
    unknown = client.post("/api/status", json={"ref": "NOPE-0001", "token": DEMO_STATUS_TOKEN})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()  # a ref alone reveals nothing


def test_readers_see_no_author_and_claims_are_exclusive(fresh):
    a = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    b = fresh.post("/api/queue/claim", headers=SECOND).json()["manuscript"]
    assert a["ref"] != b["ref"]
    assert "author" not in json.dumps(a).lower()
    assert "email" not in json.dumps(a).lower()
    # Claiming again returns the manuscript you already hold.
    assert fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]["ref"] == a["ref"]


def test_tiebreaks_are_claimed_first(fresh):
    db = fresh.app.state.db
    tiebreaks = {
        s["_id"] for s in db.submissions.find({"status": "tiebreak", "read_by": {"$ne": "r-tern"}})
    }
    claimed = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    assert claimed["ref"] in tiebreaks
    assert claimed["tiebreak"] is True


def test_a_read_moves_the_manuscript_on(fresh):
    m = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    r = fresh.post(f"/api/queue/{m['ref']}/read", json={"scores": SCORES}, headers=READER)
    assert r.status_code == 201
    assert r.json()["status"] in {"reading", "tiebreak", "editor"}
    twice = fresh.post(f"/api/queue/{m['ref']}/read", json={"scores": SCORES}, headers=READER)
    assert twice.json()["error"]["code"] == "lease_lost"
    # Other readers' identities stay hidden in the reply.
    assert all(x["reader"] in {"r-tern", "another reader"} for x in r.json()["reads"])


def test_an_expired_lease_loses_the_read_and_frees_the_manuscript(fresh):
    clock = fresh.app.state.clock
    m = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    clock.set(clock.now() + timedelta(hours=2))
    late = fresh.post(f"/api/queue/{m['ref']}/read", json={"scores": SCORES}, headers=READER)
    assert late.status_code == 409
    taken = fresh.post("/api/queue/claim", headers=SECOND).json()["manuscript"]
    assert taken["ref"] == m["ref"] or taken["tiebreak"]


def test_release_puts_it_back(fresh):
    m = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    assert fresh.post(f"/api/queue/{m['ref']}/release", headers=READER).status_code == 204
    assert fresh.get("/api/queue", headers=READER).json()["current"] is None


def test_bad_scores_are_rejected(fresh):
    m = fresh.post("/api/queue/claim", headers=READER).json()["manuscript"]
    r = fresh.post(
        f"/api/queue/{m['ref']}/read", json={"scores": {**SCORES, "fit": 9}}, headers=READER
    )
    assert r.status_code == 400
    assert r.json()["error"]["details"] == [{"field": "fit", "message": "Score from 1 to 5."}]
    missing = fresh.post(
        f"/api/queue/{m['ref']}/read", json={"scores": {"voice": 3}}, headers=READER
    )
    assert missing.status_code == 422


def test_auth_and_roles(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/api/desk", headers=READER).status_code == 403
    assert client.get("/api/me", headers=EDITOR).json()["role"] == "editor"


def test_desk_sorts_filters_and_pages(client):
    page = client.get("/api/desk?per_page=5", headers=EDITOR).json()
    scores = [i["calibrated"] for i in page["items"]]
    assert scores == sorted(scores, reverse=True)
    assert page["pages"] == -(-page["total"] // 5)
    genre = page["genres"][0]
    filtered = client.get(f"/api/desk?genre={genre}&per_page=50", headers=EDITOR).json()
    assert all(i["genre"] == genre for i in filtered["items"])
    raw = client.get("/api/desk?sort=raw&per_page=50", headers=EDITOR).json()
    assert [i["raw_rank"] for i in raw["items"]] == list(range(1, raw["total"] + 1))
    assert client.get("/api/desk?sort=colour", headers=EDITOR).status_code == 400
    assert client.get("/api/desk?page=0", headers=EDITOR).status_code == 422


def test_decision_follows_the_workflow_and_shows_to_the_author(fresh, submission):
    item = fresh.get("/api/desk", headers=EDITOR).json()["items"][0]
    ok = fresh.post(
        f"/api/desk/{item['ref']}/decision", json={"decision": "full_requested"}, headers=EDITOR
    )
    assert ok.json()["status"] == "full_requested"
    jump = fresh.post(
        f"/api/desk/{item['ref']}/decision", json={"decision": "full_requested"}, headers=EDITOR
    )
    assert jump.json()["error"]["code"] == "invalid_transition"
    events = list(fresh.app.state.db.events.find({"ref": item["ref"]}))
    assert events[-1]["to"] == "full_requested"


def test_calibration_report_recovers_the_planted_leniencies(client):
    from saltmarsh_submissions.seed import READERS

    report = client.get("/api/desk/calibration", headers=EDITOR).json()
    truth = {r.id: r.leniency for r in READERS}
    for r in report["readers"]:
        assert abs(r["leniency"] - truth[r["id"]]) < 0.8, r
    order = [r["id"] for r in report["readers"]]
    assert order[0] == "r-knot" and order[-1] == "r-dunlin"  # harshest first
    a = report["agreement"]
    assert a["calibrated_kappa"] > a["raw_kappa"]
    assert report["history"]["calibrated_hits"] >= report["history"]["raw_hits"]


def test_request_ids_are_echoed(client):
    r = client.get("/api/health", headers={"x-request-id": "trace-me"})
    assert r.headers["x-request-id"] == "trace-me"

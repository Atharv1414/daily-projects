"""The API end to end on an in-memory database."""

import json
from datetime import datetime

import pytest
from conftest import BENCH, NEXT, TODAY, request_body

from patchwell_repairs.catalogue import ITEMS
from patchwell_repairs.cli import CONTRACT, record
from patchwell_repairs.config import DEMO_TICKET_REF, DEMO_TICKET_TOKEN, LONDON


def book(client, key="request-0001", **changes):
    return client.post(
        "/api/bookings", json=request_body(**changes), headers={"Idempotency-Key": key}
    )


def code(value):
    return {"X-Ticket-Code": value}


def test_home_has_what_the_front_page_needs(client):
    body = client.get("/api/home").json()
    assert [s["date"] for s in body["sessions"]] == [TODAY, NEXT, "2027-02-06"]
    assert body["totals"]["tried"] == sum(body["totals"][k] for k in ("fixed", "advice", "beyond"))
    assert len(body["latest"]) == 4
    assert all(e["outcome"] == "fixed" for e in body["latest"])
    assert {n["what"] for n in body["not_today"]} >= {"Microwaves"}


def test_items_carry_live_odds(client):
    items = client.get("/api/items").json()["items"]
    assert [i["id"] for i in items] == [i.id for i in ITEMS]
    for item in items:
        assert item["tried"] == sum(p["odds"]["tried"] for p in item["parts"])
        for part in item["parts"]:
            odds = part["odds"]
            assert 0 <= odds["low"] <= odds["chance"] <= odds["high"] <= 1
            assert "planted" not in part


def test_booking_gives_a_private_ticket(fresh):
    response = book(fresh, start="11:00", note="  It was my gran's ")
    assert response.status_code == 201
    ticket = response.json()
    assert (ticket["start"], ticket["end"], ticket["status"]) == ("11:00", "11:30", "booked")
    assert ticket["note"] == "It was my gran's"
    seen = fresh.get(f"/api/bookings/{ticket['ref']}", headers=code(ticket["token"].lower()))
    assert seen.status_code == 200
    assert "token" not in seen.json()


def test_secrets_are_stored_only_as_hashes(fresh):
    ticket = book(fresh, key="a-secret-request-key").json()
    stored = json.dumps(fresh.app.state.db.slots.find_one({"booking.ref": ticket["ref"]}))
    assert ticket["token"] not in stored
    assert "a-secret-request-key" not in stored


def test_wrong_code_and_unknown_ticket_look_the_same(client):
    wrong = client.get(f"/api/bookings/{DEMO_TICKET_REF}", headers=code("WREN-0000"))
    unknown = client.get("/api/bookings/PC-0001", headers=code(DEMO_TICKET_TOKEN))
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_a_repeated_request_gets_the_same_ticket_and_one_bench(fresh):
    booked = {"status": "booked"}
    before = fresh.app.state.db.slots.count_documents(booked)
    first = book(fresh, key="retry-after-timeout")
    again = book(fresh, key="retry-after-timeout")
    assert (first.status_code, again.status_code) == (201, 200)
    assert first.json() == again.json()
    assert fresh.app.state.db.slots.count_documents(booked) == before + 1


def test_a_key_cannot_be_reused_for_something_else(fresh):
    book(fresh, key="one-key-one-job")
    response = book(fresh, key="one-key-one-job", item="chair", part="legs")
    assert response.status_code == 409


def test_a_full_time_offers_others(fresh):
    answers = [book(fresh, key=f"visitor-{n:04d}", start="11:00") for n in range(8)]
    refused = [a for a in answers if a.status_code == 409]
    assert refused
    error = refused[0].json()["error"]
    assert error["code"] == "slot_taken"
    assert error["details"]
    assert all(t["free"] > 0 and t["start"] != "11:00" for t in error["details"])


def test_cancelling_frees_the_bench_and_the_ticket(fresh):
    ticket = book(fresh).json()
    url = f"/api/bookings/{ticket['ref']}"
    assert fresh.delete(url, headers=code("WREN-0000")).status_code == 401
    assert fresh.delete(url, headers=code(ticket["token"])).status_code == 204
    assert fresh.get(url, headers=code(ticket["token"])).status_code == 401
    assert book(fresh, key="somebody-else").status_code == 201


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"name": "   "}, "name"),
        ({"name": "x" * 41}, "name"),
        ({"note": "x" * 281}, "note"),
        ({"session": "next week"}, "session"),
        ({"start": "11"}, "start"),
        ({"item": "microwave"}, ""),
        ({"part": "elbow"}, ""),
        ({"email": "a@example.com"}, "email"),
    ],
)
def test_bad_bookings_say_which_field(client, changes, field):
    response = book(client, **changes)
    assert response.status_code == 422
    assert field in [d["field"] for d in response.json()["error"]["details"]]


def test_a_booking_needs_an_idempotency_key(client):
    assert client.post("/api/bookings", json=request_body()).status_code == 422


def test_unknown_days_and_items(client):
    assert book(client, session="2027-01-10").status_code == 404
    assert client.get("/api/times?session=2027-01-10&item=lamp").status_code == 404
    assert client.get(f"/api/times?session={NEXT}&item=piano").status_code == 404
    assert client.get("/api/times?session=soon&item=lamp").status_code == 422


def test_times_that_have_started_are_gone(fresh, clock):
    clock.set(datetime(2027, 1, 9, 11, 10, tzinfo=LONDON))
    times = fresh.get(f"/api/times?session={TODAY}&item=lamp").json()["times"]
    assert all(t["free"] == 0 for t in times if t["start"] <= "11:00")
    late = book(fresh, session=TODAY, start="11:00")
    assert late.json()["error"]["code"] == "not_allowed_now"
    whenever = book(fresh, key="any-time-today", session=TODAY, item="chair", part="legs")
    assert whenever.status_code == 409 or whenever.json()["start"] > "11:10"


def test_past_sessions_cannot_be_booked(fresh, clock):
    clock.set(datetime(2027, 1, 24, 9, 0, tzinfo=LONDON))
    assert book(fresh).json()["error"]["code"] == "not_allowed_now"


def test_the_bench_needs_the_code(client):
    url = f"/api/bench?session={TODAY}"
    assert client.get(url).status_code == 401
    assert client.get(url, headers={"Authorization": "Bearer nope"}).status_code == 401
    board = client.get(url, headers=BENCH).json()
    assert board["today"] is True
    assert len(board["people"]) == 5
    assert "token_hash" not in json.dumps(board)


def waiting_job(client):
    board = client.get(f"/api/bench?session={TODAY}", headers=BENCH).json()
    return next(s for p in board["people"] for s in p["slots"] if s["status"] == "booked")


def test_a_job_goes_from_waiting_to_the_ledger(fresh):
    job = waiting_job(fresh)
    url = f"/api/bench/{job['id']}"
    result = {"outcome": "fixed", "note": "Zebra-striped gaffer tape, holding well"}
    assert fresh.post(f"{url}/finish", json=result, headers=BENCH).status_code == 409
    assert fresh.post(f"{url}/start", headers=BENCH).json()["status"] == "mending"
    assert fresh.post(f"{url}/start", headers=BENCH).status_code == 409
    before = fresh.get("/api/home").json()["totals"]["fixed"]
    assert fresh.post(f"{url}/finish", json=result, headers=BENCH).json()["status"] == "done"
    assert fresh.get("/api/home").json()["totals"]["fixed"] == before + 1
    found = fresh.get("/api/ledger?q=zebra").json()
    assert (found["total"], found["entries"][0]["id"]) == (1, job["id"])


def test_finishing_again_after_a_crash_counts_once(fresh):
    job = waiting_job(fresh)
    url = f"/api/bench/{job['id']}"
    fresh.post(f"{url}/start", headers=BENCH)
    first = {"outcome": "beyond", "note": "Cracked right through"}
    fresh.post(f"{url}/finish", json=first, headers=BENCH)
    # As if we had stopped after writing the ledger and before closing the bench.
    db = fresh.app.state.db
    db.slots.update_one({"_id": job["id"]}, {"$set": {"status": "mending"}})
    second = {"outcome": "fixed", "note": "Pressed the wrong button"}
    answer = fresh.post(f"{url}/finish", json=second, headers=BENCH).json()
    assert answer["outcome"] == "beyond"
    assert db.repairs.count_documents({"_id": job["id"]}) == 1


def test_work_only_happens_on_the_day(fresh, clock):
    job = waiting_job(fresh)
    clock.set(datetime(2027, 1, 10, 9, 0, tzinfo=LONDON))
    response = fresh.post(f"/api/bench/{job['id']}/start", headers=BENCH)
    assert response.json()["error"]["code"] == "not_allowed_now"


def test_a_job_on_the_bench_cannot_be_cancelled(fresh):
    db = fresh.app.state.db
    db.slots.update_one({"booking.ref": DEMO_TICKET_REF}, {"$set": {"status": "mending"}})
    response = fresh.delete(f"/api/bookings/{DEMO_TICKET_REF}", headers=code(DEMO_TICKET_TOKEN))
    assert response.status_code == 409


def test_ledger_filters_combine_and_page(client):
    everything = client.get("/api/ledger").json()
    lamps = client.get("/api/ledger?item=lamp&outcome=fixed").json()
    assert 0 < lamps["total"] < everything["total"]
    assert {(e["item"], e["outcome"]) for e in lamps["entries"]} == {("lamp", "fixed")}
    last = client.get(f"/api/ledger?page={everything['pages']}").json()
    assert 1 <= len(last["entries"]) <= 12
    dates = [e["date"] for e in everything["entries"]]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.parametrize("q", ["moth", "MOTH hol", "darn's moth", " the moth "])
def test_search_matches_the_start_of_words(client, q):
    found = client.get("/api/ledger", params={"q": q}).json()
    if q == "darn's moth":  # reads as "darns", which nobody wrote
        assert found["total"] == 0
    else:
        assert found["total"] > 0
        assert all("moth" in e["note"].lower() for e in found["entries"])


@pytest.mark.parametrize("q", [".*", "$where", "(((", "^", "\\"])
def test_search_text_is_never_a_pattern(client, q):
    assert client.get("/api/ledger", params={"q": q}).status_code == 200


def test_every_reply_has_a_request_id(client):
    assert client.get("/api/health").headers["x-request-id"]
    sent = client.get("/api/health", headers={"X-Request-Id": "abc"})
    assert sent.headers["x-request-id"] == "abc"


def test_the_recorded_contract_is_current():
    """The website's tests replay this file. If it is stale: `make contract`."""
    assert json.loads(CONTRACT.read_text()) == record()

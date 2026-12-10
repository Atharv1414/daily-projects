import json

import pytest

from haverseed_library.cli import CONTRACT, record_contract
from haverseed_library.db import migrate
from haverseed_library.seed import build_history

from .conftest import DESK, MEMBER, NEW, TODAY


def test_health_and_request_id(client):
    response = client.get("/api/health")
    assert response.json() == {"status": "ok", "varieties": 24}
    assert len(response.headers["x-request-id"]) == 12


def test_contract_is_up_to_date():
    """The website is tested against this file, so it must be what the API really answers."""
    assert json.loads(CONTRACT.read_text()) == json.loads(json.dumps(record_contract()))


def test_stats_agree_with_the_catalogue(client):
    stats, items = client.get("/api/stats").json(), client.get("/api/varieties").json()
    assert stats["packets"] == sum(i["packets"] for i in items)
    assert stats["at_risk"] == sum(i["at_risk"] for i in items)
    assert all(s["returned"] <= s["lent"] for s in stats["seasons"])


def test_variety_page_is_consistent(client):
    for item in client.get("/api/varieties").json():
        page = client.get(f"/api/varieties/{item['slug']}").json()
        assert page["packets"] == sum(b["packets"] for b in page["shelf"])
        living = {n["id"] for n in page["tree"]["batches"] if n["living"]}
        assert {b["id"] for b in page["shelf"]} <= living
        for batch in page["shelf"]:
            g = batch["germination"]
            assert g["low"] <= g["now"] <= g["high"]


def test_unknown_things_are_404_in_the_error_format(client):
    for path in ("/api/varieties/nope", "/api/batches/nope/ancestry"):
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


def test_ancestry_over_http(client):
    page = client.get("/api/varieties/winter-mast").json()
    line = client.get(f"/api/batches/{page['shelf'][0]['id']}/ancestry").json()
    assert line[-1]["parent"] is None
    assert [n["generation"] for n in line] == list(range(len(line) - 1, -1, -1))


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer "}, {"Authorization": "x"}])
def test_member_pages_need_a_card(client, header):
    assert client.get("/api/me", headers=header).status_code == 401


def test_cards_are_not_case_sensitive_and_not_stored(client):
    lower = {"Authorization": MEMBER["Authorization"].lower()}
    assert client.get("/api/me", headers=lower).json()["name"] == "Robin"
    stored = str(list(client.app.state.db.members.find()))
    assert "HAV-" not in stored


def test_desk_is_for_librarians(client):
    assert client.get("/api/desk/waiting").status_code == 401
    assert client.get("/api/desk/waiting", headers=MEMBER).status_code == 403
    assert len(client.get("/api/desk/waiting", headers=DESK).json()) == 3


def test_borrow_grow_return_test_shelve(fresh):
    before = fresh.get("/api/varieties/first-bell").json()
    body = {"varieties": ["first-bell"]}
    key = {"Idempotency-Key": "abc"}
    loan = fresh.post("/api/loans", json=body, headers=NEW | key)
    assert loan.status_code == 201
    assert fresh.post("/api/loans", json=body, headers=NEW | key).status_code == 200
    loan_id = loan.json()["loan"]["id"]
    assert loan.json()["allowance"]["left"] == 5
    assert fresh.get("/api/varieties/first-bell").json()["packets"] == before["packets"] - 1

    seed = {"variety": "first-bell", "packets": 7, "plants": 12}
    back = fresh.post(f"/api/loans/{loan_id}/returns", json=seed, headers=NEW)
    assert back.status_code == 201
    batch = back.json()["id"]
    test = {"sown": 50, "sprouted": 47}
    assert fresh.post(f"/api/batches/{batch}/tests", json=test, headers=NEW).status_code == 403
    assert fresh.post(f"/api/batches/{batch}/tests", json=test, headers=DESK).status_code == 201
    done = fresh.post(f"/api/batches/{batch}/review", json={"decision": "shelve"}, headers=DESK)
    assert done.json()["status"] == "shelf"
    after = fresh.get("/api/varieties/first-bell").json()
    assert after["packets"] == before["packets"] + 6
    assert batch in {n["id"] for n in after["tree"]["batches"]}


@pytest.mark.parametrize(
    "body",
    [
        {"varieties": []},
        {"varieties": ["first-bell", "first-bell"]},
        {"varieties": ["$ne"]},
        {"varieties": ["first-bell"], "member": "M001"},
    ],
)
def test_bad_loans_are_explained(client, body):
    response = client.post("/api/loans", json=body, headers=MEMBER)
    assert response.status_code == 422
    assert response.json()["error"]["details"]


def test_more_sprouts_than_seeds_is_refused(client):
    body = {"sown": 20, "sprouted": 21}
    assert client.post("/api/batches/W26-02/tests", json=body, headers=DESK).status_code == 422


def test_history_is_reproducible_and_sound():
    history = build_history(7, TODAY)
    assert history == build_history(7, TODAY)
    assert history != build_history(8, TODAY)
    batches = {b["_id"]: b for b in history["batches"]}
    assert len(batches) == len(history["batches"])
    for batch in batches.values():
        if batch["parent"]:
            parent = batches[batch["parent"]]
            assert parent["variety"] == batch["variety"]
            assert parent["harvested"] < batch["harvested"]
            assert batch["generation"] == parent["generation"] + 1
    assert all(len(loan["lines"]) <= 6 for loan in history["loans"])


def test_migrations_run_once(db):
    assert migrate(db) == 2
    assert migrate(db) == 2

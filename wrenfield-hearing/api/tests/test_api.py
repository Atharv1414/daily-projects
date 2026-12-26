from __future__ import annotations

import logging

import pytest

DETAILS = {"name": "Ada Finch", "email": "ada@example.com", "phone": "07700 900123"}
HOLD = {"service": "check", "day": "2027-01-11", "start": 36}


def hold(client, key="key-00000001", **changes):
    return client.post("/api/visits", json={**HOLD, **changes}, headers={"Idempotency-Key": key})


def test_health_names_the_database(client, engine):
    assert client.get("/api/health").json()["database"] == engine.dialect.name


def test_a_visit_from_start_to_finish(client):
    query = {"service": "check", "from": "2027-01-11", "days": 2}
    days = client.get("/api/availability", params=query).json()
    assert [d["day"] for d in days] == ["2027-01-11", "2027-01-12"]
    assert days[0]["times"][0] == {"start": 36, "staff": [1, 3]}

    held = hold(client)
    assert held.status_code == 201
    visit = held.json()
    code = {"X-Visit-Code": visit["code"]}
    path = f"/api/visits/{visit['ref']}"
    assert client.put(f"{path}/details", json=DETAILS, headers=code).json()["status"] == "booked"
    move = {"day": "2027-01-12", "start": 40}
    assert client.put(f"{path}/time", json=move, headers=code).json()["day"] == "2027-01-12"
    assert client.get(path, headers=code).json()["name"] == "Ada Finch"
    assert client.delete(path, headers=code).json()["status"] == "cancelled"


def test_a_retry_is_200_and_a_clash_is_409(client):
    assert hold(client).status_code == 201
    assert hold(client).status_code == 200
    clash = hold(client, key="key-00000002")
    assert clash.status_code == 409
    assert clash.json()["error"]["code"] == "slot_taken"


@pytest.mark.parametrize(
    ("field", "value", "words"),
    [
        ("email", "ada at example", "like name@example.com"),
        ("phone", "12345", "10 to 13 digits"),
        ("name", "   ", "at least 1 character"),
    ],
)
def test_mistakes_are_named_by_field(client, field, value, words):
    visit = hold(client).json()
    response = client.put(
        f"/api/visits/{visit['ref']}/details",
        json={**DETAILS, field: value},
        headers={"X-Visit-Code": visit["code"]},
    )
    assert response.status_code == 422
    (detail,) = response.json()["error"]["details"]
    assert detail["field"] == field
    assert words in detail["message"]


def test_the_code_is_required_and_checked(client):
    visit = hold(client).json()
    assert client.get(f"/api/visits/{visit['ref']}").status_code == 422
    wrong = client.get(f"/api/visits/{visit['ref']}", headers={"X-Visit-Code": "WRONG"})
    assert wrong.status_code == 404


def test_unknown_fields_and_long_ranges_are_refused(client):
    assert hold(client, colour="blue").status_code == 422
    query = {"service": "check", "from": "2027-01-11", "days": 400}
    assert client.get("/api/availability", params=query).status_code == 422


def test_logs_hold_no_references_or_names(client, caplog):
    with caplog.at_level(logging.INFO, logger="wrenfield"):
        visit = hold(client).json()
        code = {"X-Visit-Code": visit["code"]}
        client.put(f"/api/visits/{visit['ref']}/details", json=DETAILS, headers=code)
    assert "/api/visits/{ref}/details" in caplog.text
    for private in (visit["ref"], visit["code"], "Ada", "example.com"):
        assert private not in caplog.text

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _setup_team(client, min_cover=1):
    team = client.post("/teams", json={"name": "Customer Service", "min_cover": min_cover}, headers=client.hr)
    assert team.status_code == 201
    team_id = team.json()["id"]

    def hire(name, **extra):
        body = {
            "name": name,
            "email": f"{name.lower()}@example.com",
            "team_id": team_id,
            "start_date": "2021-04-01",
            **extra,
        }
        response = client.post("/employees", json=body, headers=client.hr)
        assert response.status_code == 201, response.text
        data = response.json()
        return data["id"], {"X-API-Key": data["api_key"]}

    manager_id, manager = hire("Morgan", role="manager")
    alex_id, alex = hire("Alex", manager_id=manager_id)
    sam_id, sam = hire("Sam", manager_id=manager_id, working_pattern="MON,TUE,WED,THU")
    return team_id, (manager_id, manager), (alex_id, alex), (sam_id, sam)


def test_health_and_bank_holidays(client):
    assert client.get("/health").json()["status"] == "ok"
    holidays = client.get("/bank-holidays/2027").json()
    assert holidays[-1] == {"date": "2027-12-28", "name": "Boxing Day (substitute day)"}
    error = client.get("/bank-holidays/2031")
    assert error.status_code == 422 and error.json()["error"]["code"] == "unsupported_year"


def test_authentication_and_roles(client):
    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"X-API-Key": "nope"}).status_code == 401
    _, _, (_, alex), _ = _setup_team(client)
    assert client.get("/me", headers=alex).json()["name"] == "Alex"
    assert client.post("/teams", json={"name": "Nope"}, headers=alex).status_code == 403


def test_book_approve_and_balance(client):
    _, (_, manager), (alex_id, alex), _ = _setup_team(client)
    response = client.post(
        "/leave-requests",
        json={"start_date": "2027-08-02", "end_date": "2027-08-06", "end_half": True, "note": "Cornwall"},
        headers=alex,
    )
    assert response.status_code == 201
    request = response.json()
    assert (request["days"], request["status"]) == (4.5, "pending")
    assert client.get(f"/leave-requests/{request['id']}/cover-check", headers=manager).json()["ok"]

    approved = client.post(
        f"/leave-requests/{request['id']}/approve", json={"comment": "Fine"}, headers=manager
    )
    assert approved.json()["status"] == "approved"
    balance = client.get("/me/balance", headers=alex).json()
    assert (balance["allowance"], balance["approved"], balance["available"]) == (33, 4.5, 20.5)
    assert client.get(f"/employees/{alex_id}/balance?year=2027", headers=manager).status_code == 200
    assert len(client.get("/leave-requests?status=approved", headers=manager).json()) == 1


def test_cover_breach_returns_409_with_details(client):
    _, (_, manager), (_, alex), (sam_id, sam) = _setup_team(client, min_cover=2)
    first = client.post(
        "/leave-requests", json={"start_date": "2027-03-01", "end_date": "2027-03-01"}, headers=alex
    ).json()
    assert client.post(f"/leave-requests/{first['id']}/approve", headers=manager).status_code == 200
    second = client.post(
        "/leave-requests", json={"start_date": "2027-03-01", "end_date": "2027-03-02"}, headers=sam
    ).json()
    blocked = client.post(f"/leave-requests/{second['id']}/approve", headers=manager)
    assert blocked.status_code == 409
    error = blocked.json()["error"]
    assert error["code"] == "below_minimum_cover"
    assert error["details"]["shortfalls"] == [{"date": "2027-03-01", "remaining": 1, "min_cover": 2}]
    rejected = client.post(
        f"/leave-requests/{second['id']}/reject", json={"reason": "No cover on 1 March"}, headers=manager
    )
    assert rejected.json()["status"] == "rejected"
    # The failed approval rolled back: nothing half-written.
    assert client.get(f"/leave-requests/{second['id']}", headers=sam).json()["decision_comment"] == (
        "No cover on 1 March"
    )


def test_privacy_and_validation(client):
    _, _, (alex_id, alex), (_, sam) = _setup_team(client)
    request = client.post(
        "/leave-requests", json={"start_date": "2027-04-05", "end_date": "2027-04-05"}, headers=alex
    ).json()
    assert client.get(f"/leave-requests/{request['id']}", headers=sam).status_code == 404
    assert client.get(f"/leave-requests/{request['id']}/cover-check", headers=sam).status_code == 404
    assert client.get(f"/employees/{alex_id}/balance", headers=sam).status_code == 403
    assert (
        client.post(
            f"/leave-requests/{request['id']}/reject", json={"reason": "x"}, headers=client.hr
        ).status_code
        == 422
    )
    bad = client.post(
        "/employees",
        json={"name": "Bad", "email": "not-an-email", "team_id": 1, "start_date": "2027-01-01"},
        headers=client.hr,
    )
    assert bad.status_code == 422
    cancelled = client.post(f"/leave-requests/{request['id']}/cancel", headers=alex)
    assert cancelled.json()["status"] == "cancelled"
    again = client.post(f"/leave-requests/{request['id']}/cancel", headers=alex)
    assert again.status_code == 409 and again.json()["error"]["code"] == "invalid_transition"


@pytest.mark.parametrize(
    "method, action, body",
    [
        ("GET", "", None),
        ("GET", "/cover-check", None),
        ("POST", "/approve", None),
        ("POST", "/reject", {"reason": "Not mine to reject"}),
        ("POST", "/cancel", None),
    ],
)
def test_someone_elses_request_looks_like_it_does_not_exist(client, method, action, body):
    _, _, (_, alex), (_, sam) = _setup_team(client)
    theirs = client.post(
        "/leave-requests", json={"start_date": "2027-04-05", "end_date": "2027-04-05"}, headers=alex
    ).json()["id"]
    hidden = client.request(method, f"/leave-requests/{theirs}{action}", json=body, headers=sam)
    missing = client.request(method, f"/leave-requests/999{action}", json=body, headers=sam)
    assert hidden.status_code == missing.status_code == 404
    assert hidden.text.replace(f"request {theirs} ", "request 999 ") == missing.text


def test_a_failed_save_is_not_reported_as_booked(client, monkeypatch):
    def disk_full(_session):
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(Session, "commit", disk_full)
        response = TestClient(client.app, raise_server_exceptions=False).post(
            "/leave-requests",
            json={"start_date": "2027-04-05", "end_date": "2027-04-05"},
            headers=client.hr,
        )
    assert response.status_code == 500
    assert client.get("/leave-requests", headers=client.hr).json() == []


def test_hr_replaces_a_lost_api_key(client):
    _, _, (alex_id, alex), (_, sam) = _setup_team(client)
    assert client.post(f"/employees/{alex_id}/api-key", headers=sam).status_code == 403
    replaced = client.post(f"/employees/{alex_id}/api-key", headers=client.hr)
    assert replaced.status_code == 201
    new_key = {"X-API-Key": replaced.json()["api_key"]}
    assert client.get("/me", headers=new_key).json()["id"] == alex_id
    assert client.get("/me", headers=alex).status_code == 401  # the lost key no longer works
    assert client.post("/employees/999/api-key", headers=client.hr).status_code == 404


def test_calendar_year_close_and_leaver_settlement(client):
    team_id, (_, manager), (alex_id, alex), _ = _setup_team(client)
    request = client.post(
        "/leave-requests", json={"start_date": "2027-02-15", "end_date": "2027-02-19"}, headers=alex
    ).json()
    client.post(f"/leave-requests/{request['id']}/approve", headers=manager)

    calendar = client.get(f"/teams/{team_id}/calendar?from=2027-02-15&to=2027-02-21", headers=manager).json()
    assert calendar["days"][0]["on_leave"] == ["Alex"]
    assert calendar["days"][0]["present"] == 2

    closed = client.post("/leave-years/2027/close", json={"cap": 5}, headers=client.hr).json()
    assert closed["people"] == 4 and closed["carried_over"] == 20
    assert client.post("/leave-years/2027/close", headers=manager).status_code == 403

    settlement = client.get(
        f"/employees/{alex_id}/leaver-settlement?leaving_date=2027-06-30", headers=client.hr
    ).json()
    assert settlement["outcome"] == "pay_in_lieu" and settlement["leave_taken"] == 5
    assert date.fromisoformat(settlement["leaving_date"]) == date(2027, 6, 30)

import pytest

from .conftest import COORDINATOR, VOLUNTEER


def test_health_and_public_pages_need_no_token(client):
    assert client.get("/api/health").json() == {"status": "ok", "as_of": "2026-12-03"}
    shelf = client.get("/api/shelf").json()
    assert len(shelf["categories"]) == 10
    assert [n["status"] for n in shelf["needs"]] == sorted(
        [n["status"] for n in shelf["needs"]], key=lambda s: s != "urgent"
    )
    stats = client.get("/api/stats").json()
    assert len(stats["weeks"]) == 12 and stats["totals"]["parcels"] > 500
    assert abs(sum(s["share"] for s in stats["sources"]) - 1) < 0.01


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "Bearer nope"}, {"Authorization": "Basic abc"}]
)
def test_volunteer_endpoints_need_a_known_token(client, headers):
    response = client.get("/api/vouchers/awaiting", headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorised"


def test_roles(client):
    assert client.get("/api/whoami", headers=VOLUNTEER).json() == {"role": "volunteer"}
    assert client.get("/api/whoami", headers=COORDINATOR).json() == {"role": "coordinator"}
    forbidden = client.post("/api/stock/write-offs", headers=VOLUNTEER)
    assert forbidden.status_code == 403


def test_stock_is_paginated_and_filtered(client):
    page = client.get("/api/stock?category=sauces&page=2&page_size=5", headers=VOLUNTEER).json()
    assert page["page"] == 2 and len(page["items"]) == 5 and page["total"] > 10
    assert {b["category"] for b in page["items"]} == {"sauces"}
    days = [b["days_left"] for b in page["items"]]
    assert days == sorted(days)
    soon = client.get("/api/stock?expiring_within_days=7", headers=VOLUNTEER).json()
    assert all(0 <= b["days_left"] <= 7 for b in soon["items"])
    bad = client.get("/api/stock?page_size=500", headers=VOLUNTEER)
    assert bad.status_code == 422 and bad.json()["error"]["details"]


def test_donation_round_trip_with_idempotency_key(fresh_client):
    body = {
        "source": "school",
        "donor": "Year 4 harvest",
        "lines": [{"sku": "coffee", "quantity": 12, "best_before": "2027-09-01"}],
    }
    headers = {**VOLUNTEER, "Idempotency-Key": "harvest-y4-2026"}
    first = fresh_client.post("/api/donations", json=body, headers=headers)
    assert first.status_code == 201 and first.json()["items"] == 12
    assert first.json()["kilograms"] == 1.2
    replay = fresh_client.post("/api/donations", json=body, headers=headers)
    assert replay.json()["replayed"] is True and replay.json()["id"] == first.json()["id"]
    body["lines"][0]["quantity"] = 13
    clash = fresh_client.post("/api/donations", json=body, headers=headers)
    assert clash.status_code == 409


@pytest.mark.parametrize(
    "body",
    [
        {"source": "public", "donor": "x", "lines": []},
        {"source": "aliens", "donor": "Someone", "lines": []},
        {
            "source": "public",
            "donor": "Someone",
            "lines": [{"sku": "caviar", "quantity": 1, "best_before": "2027-01-01"}],
        },
        {
            "source": "public",
            "donor": "Someone",
            "lines": [{"sku": "tea", "quantity": 0, "best_before": "2027-01-01"}],
        },
        {
            "source": "public",
            "donor": "Someone",
            "extra": True,
            "lines": [{"sku": "tea", "quantity": 1, "best_before": "2027-01-01"}],
        },
    ],
)
def test_bad_donations_are_rejected_with_details(client, body):
    response = client.post("/api/donations", json=body, headers=VOLUNTEER)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid"


def test_pack_collect_flow_over_http(fresh_client):
    awaiting = fresh_client.get("/api/vouchers/awaiting", headers=VOLUNTEER).json()
    voucher = next(v for v in awaiting if v["redemptions_in_window"] < 3)
    plan = fresh_client.post(
        "/api/parcels/plan", json={"voucher": voucher["code"]}, headers=VOLUNTEER
    ).json()
    packed = fresh_client.post("/api/parcels", json={"voucher": voucher["code"]}, headers=VOLUNTEER)
    assert packed.status_code == 201
    parcel = packed.json()
    assert parcel["items_packed"] == plan["items_packed"]
    collected = fresh_client.post(f"/api/parcels/{parcel['id']}/collect", headers=VOLUNTEER)
    assert collected.json()["status"] == "collected"
    again = fresh_client.post("/api/parcels", json={"voucher": voucher["code"]}, headers=VOLUNTEER)
    assert again.status_code == 409 and again.json()["error"]["code"] == "conflict"
    awaiting_after = fresh_client.get("/api/vouchers/awaiting", headers=VOLUNTEER).json()
    assert voucher["code"] not in {v["code"] for v in awaiting_after}


def test_household_over_allowance_gets_needs_review(client):
    awaiting = client.get("/api/vouchers/awaiting", headers=VOLUNTEER).json()
    frequent = next(v for v in awaiting if v["redemptions_in_window"] >= 3)
    response = client.post(
        "/api/parcels/plan", json={"voucher": frequent["code"]}, headers=VOLUNTEER
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "needs_review"
    ok = client.post(
        "/api/parcels/plan",
        json={"voucher": frequent["code"], "override_review": True},
        headers=COORDINATOR,
    )
    assert ok.status_code == 200


@pytest.mark.parametrize("code", ["WFB-0000-AAAA", "nonsense", "WFB-AAAA-AAAI"])
def test_malformed_voucher_codes_fail_validation(client, code):
    response = client.post("/api/parcels/plan", json={"voucher": code}, headers=VOLUNTEER)
    assert response.status_code == 422


def test_write_offs_need_a_coordinator_and_are_idempotent(fresh_client):
    first = fresh_client.post("/api/stock/write-offs", headers=COORDINATOR).json()
    second = fresh_client.post("/api/stock/write-offs", headers=COORDINATOR).json()
    assert first["written_off_batches"] >= 0 and second == {"written_off_batches": 0}


def test_responses_carry_timing_and_request_ids(client):
    response = client.get("/api/shelf", headers={"x-request-id": "abc123"})
    assert response.headers["x-request-id"] == "abc123"
    assert response.headers["server-timing"].startswith("app;dur=")

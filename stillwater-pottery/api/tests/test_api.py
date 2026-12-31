"""The HTTP surface, through FastAPI's TestClient, plus the tests that need a real
MongoDB server."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest

requires_mongo = pytest.mark.skipif(
    not os.environ.get("MONGO_URL"), reason="needs a real MongoDB server (set MONGO_URL)"
)

GLAZE_FIRING = "walter-20270120"


def booking_body(member="SW-0421", litres=8.0, pieces=2, glaze_ids=()):
    return {
        "member": member,
        "litres": litres,
        "pieces": pieces,
        "glaze_ids": list(glaze_ids),
        "note": "",
    }


def test_health_names_the_database_in_use(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["database"] in {"mongodb", "mongomock"}
    assert body["contract_version"] == 1


def test_rules_carry_the_calibrated_thresholds(client):
    body = client.get("/api/rules").json()
    cones = {cone["cone"]: cone for cone in body["cones"]}
    assert cones["6"]["temperature_c"] == 1222
    assert cones["6"]["heatwork"] > cones["5"]["heatwork"]
    assert {kiln["id"] for kiln in body["kilns"]} == {"beatrice", "walter", "nook"}


def test_the_diary_is_served_with_remaining_space(client):
    firings = client.get("/api/firings").json()
    assert firings
    first = firings[0]
    assert first["remaining_litres"] == first["capacity_litres"] - first["booked_litres"]
    assert first["bookings"] == 0


def test_booking_over_http_returns_a_reference(client):
    response = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings",
        json=booking_body(litres=12),
        headers={"Idempotency-Key": "http-key-0001"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["reference"].startswith("SF-")
    assert body["member"] == "SW-0421"
    assert body["replayed"] is False


def test_a_replayed_request_is_marked_as_such(client):
    headers = {"Idempotency-Key": "http-key-0002"}
    first = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings", json=booking_body(), headers=headers
    ).json()
    second = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings", json=booking_body(), headers=headers
    ).json()
    assert second["replayed"] is True
    assert first["reference"] == second["reference"]


def test_a_booking_without_an_idempotency_key_is_rejected(client):
    response = client.post(f"/api/firings/{GLAZE_FIRING}/bookings", json=booking_body())
    assert response.status_code == 422


def test_unknown_fields_in_a_booking_are_rejected(client):
    response = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings",
        json={**booking_body(), "discount": 100},
        headers={"Idempotency-Key": "http-key-0003"},
    )
    assert response.status_code == 422


def test_a_full_firing_answers_409_with_a_reason(client):
    for index in range(8):
        client.post(
            f"/api/firings/{GLAZE_FIRING}/bookings",
            json=booking_body(member=f"SW-{2000 + index}", litres=25),
            headers={"Idempotency-Key": f"http-fill-{index:04d}"},
        )
    response = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings",
        json=booking_body(member="SW-3000", litres=25),
        headers={"Idempotency-Key": "http-key-0004"},
    )
    assert response.status_code == 409
    assert response.json()["error"] == "no_space"
    assert "litres left" in response.json()["detail"]


def test_cancelling_over_http_releases_the_space(client):
    booking = client.post(
        f"/api/firings/{GLAZE_FIRING}/bookings",
        json=booking_body(litres=14),
        headers={"Idempotency-Key": "http-key-0005"},
    ).json()
    response = client.delete(f"/api/bookings/{booking['reference']}")
    assert response.status_code == 200
    assert response.json()["litres_released"] == 14
    firing = next(row for row in client.get("/api/firings").json() if row["id"] == GLAZE_FIRING)
    assert firing["booked_litres"] == 0


def test_the_glaze_library_pages(client):
    first = client.get("/api/glazes", params={"limit": 5}).json()
    assert first["limit"] == 5 and len(first["items"]) == 5
    assert first["total"] > 30
    second = client.get("/api/glazes", params={"limit": 5, "offset": 5}).json()
    first_ids = {item["id"] for item in first["items"]}
    assert first_ids & {item["id"] for item in second["items"]} == set()


def test_the_glaze_library_filters(client):
    cone_six = client.get("/api/glazes", params={"cone": "6", "limit": 100}).json()
    assert cone_six["items"]
    assert all("6" in item["cones"] for item in cone_six["items"])
    matt = client.get("/api/glazes", params={"finish": "matt", "limit": 100}).json()
    assert all(item["finish"] == "matt" for item in matt["items"])
    food_safe = client.get("/api/glazes", params={"food_safe": True, "limit": 100}).json()
    assert all(item["food_safe"] for item in food_safe["items"])


def test_a_nonsense_filter_is_refused(client):
    assert client.get("/api/glazes", params={"finish": "sparkly"}).status_code == 422
    assert client.get("/api/glazes", params={"cone": "42"}).status_code == 500
    assert client.get("/api/glazes", params={"offset": -1}).status_code == 422


def test_the_page_size_is_capped(client):
    body = client.get("/api/glazes", params={"limit": 5000}).json()
    assert body["limit"] == 100


def test_layering_two_glazes_is_explained(client):
    body = client.get(
        "/api/glazes/layer",
        params={"under": "satin-white-none", "over": "celadon-none", "cone": "6"},
    ).json()
    assert body["verdict"] in {"good", "watch", "no"}
    assert body["notes"]
    assert body["colour"].startswith("#")


def test_layering_a_glaze_with_itself_is_refused(client):
    response = client.get(
        "/api/glazes/layer",
        params={"under": "celadon-none", "over": "celadon-none", "cone": "6"},
    )
    assert response.status_code == 422
    assert "two different" in response.json()["detail"]


def test_evaluating_a_schedule_over_http(client):
    body = client.post(
        "/api/schedules/evaluate",
        json={
            "segments": [
                {"to_c": 600, "rate_c_per_hour": 100},
                {"to_c": 1222, "rate_c_per_hour": 60, "hold_minutes": 15},
            ]
        },
    ).json()
    assert body["cone_reached"] == "6"
    assert body["cone_equivalent"] > 6
    assert body["total_hours"] > 10


def test_an_impossible_schedule_answers_422(client):
    response = client.post(
        "/api/schedules/evaluate",
        json={
            "segments": [
                {"to_c": 900, "rate_c_per_hour": 60},
                {"to_c": 600, "rate_c_per_hour": 60},
            ]
        },
    )
    assert response.status_code == 422
    assert response.json()["error"] == "validation_failed"


def test_the_suggested_programme_is_served(client):
    body = client.get("/api/schedules/suggested", params={"cone": "6"}).json()
    assert len(body["segments"]) == 4
    assert body["peak_needed_at_150_c_per_hour"] > 1222


def test_kiln_load_is_grouped_by_week(client):
    rows = client.get("/api/kiln-load").json()
    assert rows
    assert rows == sorted(rows, key=lambda row: (row["week_starting"], row["kiln_id"]))
    assert all(0 <= row["utilisation"] <= 1 for row in rows)


def test_staff_endpoints_need_the_staff_key(client):
    unauthorised = client.post(f"/api/firings/{GLAZE_FIRING}/status", params={"status": "firing"})
    assert unauthorised.status_code == 401
    wrong = client.post(
        f"/api/firings/{GLAZE_FIRING}/status",
        params={"status": "firing"},
        headers={"X-Staff-Key": "guess"},
    )
    assert wrong.status_code == 401
    right = client.post(
        f"/api/firings/{GLAZE_FIRING}/status",
        params={"status": "firing"},
        headers={"X-Staff-Key": "open-sesame"},
    )
    assert right.status_code == 200 and right.json()["changed"] == 1


def test_openapi_describes_every_route(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/firings/{firing_id}/bookings" in paths
    assert "/api/glazes/layer" in paths


# --- tests that need a real MongoDB server ----------------------------------


@requires_mongo
@pytest.mark.mongo
def test_the_schema_validator_refuses_a_bad_firing(database):
    from pymongo.errors import WriteError

    with pytest.raises(WriteError):
        database["firings"].insert_one(
            {
                "_id": "broken",
                "kiln_id": "walter",
                "type": "midnight",  # not in the enum
                "cone": "6",
                "status": "open",
                "starts_at": None,
                "capacity_litres": 220,
                "booked_litres": 0,
                "remaining_litres": 220,
                "bookings": [],
            }
        )


@requires_mongo
@pytest.mark.mongo
def test_the_validator_refuses_a_malformed_member_reference(database):
    from pymongo.errors import WriteError

    with pytest.raises(WriteError):
        database["firings"].update_one(
            {"_id": GLAZE_FIRING},
            {
                "$push": {
                    "bookings": {
                        "reference": "SF-AAAAAA",
                        "member": "bob",
                        "litres": 2.0,
                        "pieces": 1,
                        "booked_at": "yesterday",
                    }
                }
            },
        )


def _pad_diary(database, rows: int = 3_000) -> None:
    """A query planner will happily scan two dozen documents. Padding the collection
    is what makes the choice of index visible in the plan."""
    from datetime import UTC, datetime, timedelta

    base = datetime(2030, 1, 1, tzinfo=UTC)
    database["firings"].insert_many(
        [
            {
                "_id": f"pad-{index}",
                "kiln_id": "walter",
                "type": "glaze",
                "cone": "6" if index % 3 else "9",
                "status": "done",
                "starts_at": base + timedelta(days=index),
                "capacity_litres": 220.0,
                "booked_litres": 0.0,
                "remaining_litres": 220.0,
                "bookings": [],
            }
            for index in range(rows)
        ]
    )


@requires_mongo
@pytest.mark.mongo
def test_the_diary_index_is_actually_used(database):
    _pad_diary(database)
    plan = database["firings"].find({"status": "open", "cone": "6"}).explain()
    winning = str(plan["queryPlanner"]["winningPlan"])
    assert "IXSCAN" in winning, winning
    assert "open_by_cone" in winning, winning


@requires_mongo
@pytest.mark.mongo
def test_two_members_cannot_book_the_last_shelf_at_once(settings, database, contract):
    """The point of the conditional update: 20 threads, 11 litres each, 220 litres of
    kiln. Exactly 20 should succeed and the twenty-first attempt must fail."""
    from stillwater_api.errors import CapacityError, ConflictError
    from stillwater_api.service import StudioService

    def attempt(index: int) -> bool:
        service = StudioService(database, contract, real_server=True)
        try:
            service.book(
                GLAZE_FIRING,
                {
                    "member": f"SW-{4000 + index}",
                    "litres": 11.0,
                    "pieces": 1,
                    "glaze_ids": [],
                    "note": "",
                },
                f"race-key-{index:04d}",
            )
            return True
        except (CapacityError, ConflictError):
            return False

    with ThreadPoolExecutor(max_workers=12) as pool:
        outcomes = list(pool.map(attempt, range(24)))

    firing = database["firings"].find_one({"_id": GLAZE_FIRING})
    assert sum(outcomes) == 20
    assert firing["booked_litres"] == 220.0
    assert firing["remaining_litres"] == 0.0
    assert len(firing["bookings"]) == 20


@requires_mongo
@pytest.mark.mongo
def test_the_aggregation_and_the_python_fallback_agree(database):
    from stillwater_api.repository import kiln_load

    assert kiln_load(database, real_server=True) == kiln_load(database, real_server=False)


@requires_mongo
@pytest.mark.mongo
def test_a_receipt_key_can_only_be_claimed_once(database):
    """What makes a replayed booking safe: the receipt's _id is unique, so the second
    writer loses the race and the caller reads the first writer's booking back."""
    from pymongo.errors import DuplicateKeyError

    database["receipts"].insert_one({"_id": "claimed-key", "booking": {"reference": "SF-AAAAAA"}})
    with pytest.raises(DuplicateKeyError):
        database["receipts"].insert_one(
            {"_id": "claimed-key", "booking": {"reference": "SF-BBBBBB"}}
        )


@requires_mongo
@pytest.mark.mongo
def test_the_booking_reference_index_is_used_for_cancellation(database):
    _pad_diary(database)
    plan = database["firings"].find({"bookings.reference": "SF-AAAAAA"}).explain()
    winning = str(plan["queryPlanner"]["winningPlan"])
    assert "IXSCAN" in winning, winning
    assert "booking_reference" in winning, winning

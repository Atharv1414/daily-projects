from __future__ import annotations

from datetime import datetime

import pytest
from conftest import SAILING, booking
from sqlalchemy import select

from hestray_api.db import bookings
from hestray_api.packing import LEGS
from hestray_api.ship import LANES

LORRY = ("lorry", 1050, 370)
LONG_LORRY = ("lorry", 1600, 370)


def rows(engine):
    with engine.connect() as conn:
        return list(conn.execute(select(bookings).order_by(bookings.c.id)).mappings())


def assert_deck_is_legal(engine):
    for lane in LANES:
        for leg in range(LEGS):
            here = [r for r in rows(engine) if r["lane"] == lane.number]
            here = [r for r in here if r["board"] <= leg < r["alight"]]
            assert sum(r["length_cm"] + 40 for r in here) <= lane.length
            assert all(r["height_cm"] <= lane.height for r in here)


def test_ship_and_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    ship = client.get("/api/ship").json()
    assert [p["code"] for p in ship["ports"]] == ["KIL", "HES", "HSK"]
    assert ship["today"] == "2027-05-12"


def test_sailings_go_the_right_way_with_times_for_that_port(client):
    found = client.get("/api/sailings?day=2027-05-13&origin=HES&destination=HSK").json()["sailings"]
    assert [s["leaves"][11:] for s in found] == ["08:05", "12:50", "17:35"]
    assert found[0]["calls_at"] == ["HES", "HSK"]
    assert found[0]["room_for"] == {"car": True, "camper": True, "lorry": True}


@pytest.mark.parametrize(
    "query",
    ["day=2027-05-11", "day=2027-08-01", "day=2027-05-13&origin=KIL&destination=KIL",
     "day=2027-05-13&origin=XXX", "day=tomorrow"],
)  # fmt: skip
def test_impossible_searches_are_refused(client, query):
    assert client.get(f"/api/sailings?{query}").status_code == 422


def test_booking_from_start_to_finish(client, book, engine):
    made = book()
    assert made.status_code == 201
    ticket = made.json()
    assert ticket["status"] == "confirmed" and ticket["fare_pence"] == 1900
    path, code = f"/api/bookings/{ticket['reference'].lower()}", {"code": ticket["code"].lower()}
    seen = client.post(f"{path}/view", json=code).json()
    assert (seen["origin"], seen["leaves"]) == ("KIL", "2027-05-13T07:15")
    assert seen["can_cancel"]
    assert client.post(f"{path}/cancel", json=code).json()["status"] == "cancelled"
    assert client.post(f"{path}/cancel", json=code).json()["status"] == "cancelled"
    assert not client.post(f"{path}/view", json=code).json()["can_cancel"]
    assert rows(engine)[0]["lane"] is None


def test_the_code_is_needed_and_is_not_stored(client, book, engine):
    ticket = book().json()
    wrong = client.post(f"/api/bookings/{ticket['reference']}/view", json={"code": "WRONG"})
    unknown = client.post("/api/bookings/ZZZZZZ/view", json={"code": ticket["code"]})
    assert wrong.status_code == unknown.status_code == 404
    assert wrong.json() == unknown.json()
    assert ticket["code"] not in str(dict(rows(engine)[0]))


def test_repeating_a_request_books_once(book, engine):
    first, again = book(key="same-key-1"), book(key="same-key-1")
    assert first.json() == again.json()
    assert len(rows(engine)) == 1
    clash = book(key="same-key-1", passengers=2)
    assert (clash.status_code, clash.json()["error"]) == (409, "key_reused")


def test_trying_a_vehicle_books_nothing_and_names_nobody(client, book, engine):
    book()
    body = booking(LORRY)
    answer = client.post(f"/api/sailings/{SAILING}/fit", json=body).json()
    assert answer["fits"] and answer["lane"] in (2, 3)
    assert [v["yours"] for v in answer["deck"][0]].count(True) == 1
    assert answer["deck"][1] == []  # everybody gets off at Hestray
    assert "Sam" not in str(answer) and rows(engine)[0]["reference"] not in str(answer)
    assert len(rows(engine)) == 1


def test_a_full_deck_offers_standby_and_cancelling_gives_the_place_away(client, book, engine):
    tickets = [book(LONG_LORRY).json() for _ in range(2)]  # one in each high lane
    tickets.append(book(("lorry", 1200, 370)).json())
    full = book(LONG_LORRY)
    assert (full.status_code, full.json()["error"]) == (409, "no_room")
    first = book(LONG_LORRY, standby=True).json()
    second = book(("van", 560, 255), destination="HSK", standby=True).json()
    assert first["status"] == "standby"
    assert second["status"] in {"standby", "confirmed"}
    path = f"/api/bookings/{first['reference']}/view"
    assert client.post(path, json={"code": first["code"]}).json()["standby_ahead"] == 0
    gone = tickets[0]
    done = client.post(f"/api/bookings/{gone['reference']}/cancel", json={"code": gone["code"]})
    assert done.json()["confirmed_from_standby"] >= 1
    assert client.post(path, json={"code": first["code"]}).json()["status"] == "confirmed"
    assert_deck_is_legal(engine)


def test_a_waiting_lorry_does_not_hold_up_a_motorbike(client, book):
    cars = [book().json() for _ in range(30)]
    cars = [c for c in cars if "reference" in c]
    lorry = book(LORRY, standby=True).json()
    bike = book(("car", 450, 165), standby=True).json()
    assert lorry["status"] == bike["status"] == "standby"
    client.post(f"/api/bookings/{cars[0]['reference']}/cancel", json={"code": cars[0]["code"]})

    def status(t):
        path = f"/api/bookings/{t['reference']}/view"
        return client.post(path, json={"code": t["code"]}).json()["status"]

    assert (status(lorry), status(bike)) == ("standby", "confirmed")


def test_people_count_on_each_leg(client, book):
    for _ in range(10):
        assert book(None, passengers=9).status_code == 201
    assert book(None, passengers=6).json()["error"] == "no_room"
    assert book(None, passengers=5).status_code == 201
    assert book(None, origin="HES", destination="HSK", passengers=9).status_code == 201
    assert book(None, destination="HSK", passengers=1).json()["error"] == "no_room"
    answer = client.post(f"/api/sailings/{SAILING}/fit", json=booking()).json()
    assert answer["reason"] == "passengers"


def test_booking_closes_half_an_hour_before_that_port(book, clock, client):
    clock.now = datetime(2027, 5, 13, 6, 46)
    assert book().json()["error"] == "closed"
    assert book(origin="HES", destination="HSK").status_code == 201
    listed = client.get("/api/sailings?day=2027-05-13").json()["sailings"]
    assert [s["open"] for s in listed] == [False, True, True]


def test_too_late_to_cancel(book, clock, client):
    ticket = book().json()
    clock.now = datetime(2027, 5, 13, 7, 0)
    late = client.post(f"/api/bookings/{ticket['reference']}/cancel", json={"code": ticket["code"]})
    assert late.json()["error"] == "closed"


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"vehicle": {"type": "car", "length_cm": 900, "height_cm": 165}}, "between 2.5 and 5.6"),
        ({"vehicle": {"type": "lorry", "length_cm": 900, "height_cm": 431}}, "4.3 metres"),
        ({"vehicle": {"type": "tank", "length_cm": 900, "height_cm": 200}}, "kind of vehicle"),
        ({"passengers": 10}, "ring the pier"),
        ({"destination": "KIL"}, "does not go that way"),
        ({"name": " x "}, "who the booking is for"),
        ({"email": "sam@example"}, "email"),
        ({"sailing": "nope"}, "no sailing"),
    ],
)
def test_mistakes_are_explained(client, change, says):
    response = client.post(
        "/api/bookings", json=booking() | change, headers={"Idempotency-Key": "mistake-1"}
    )
    assert response.status_code in (404, 422)
    assert says in response.json()["message"]


def test_busy_days_take_the_fullest_leg(client, book):
    book(("lorry", 1000, 370))
    book(("lorry", 1000, 370), origin="HES", destination="HSK")
    book(("car", 400, 160), origin="HES", destination="HSK")
    days = {d["date"]: d for d in client.get("/api/busy?days=3").json()["days"]}
    thursday = days["2027-05-13"]
    assert thursday["sailings"] == 6
    assert thursday["fullest_percent"] == round(100 * (1040 + 440) / 11750)
    assert thursday["busiest"] == 1
    assert days["2027-05-12"]["deck_percent"] == 0


def test_the_front_page_sailing_is_remembered_for_five_minutes(client, book, clock):
    assert client.get("/api/tightest").json() == {"code": "270512-3"}  # nothing is tight yet
    clock.now = datetime(2027, 5, 12, 9, 3)
    for _ in range(2):
        book(LONG_LORRY)
    book(("lorry", 1100, 370))
    book(("lorry", 1100, 370))
    assert client.get("/api/tightest").json() == {"code": "270512-3"}
    clock.now = datetime(2027, 5, 12, 9, 6)
    assert client.get("/api/tightest").json() == {"code": SAILING}

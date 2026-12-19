from datetime import date

import pytest
from conftest import pledge_body

from brindlecombe_fibre.app import create_app
from brindlecombe_fibre.config import DEV_STAFF_PIN
from brindlecombe_fibre.seed import SEED_WITHDRAW_CODE


def test_town_summary_matches_its_areas(client):
    town = client.get("/api/town").json()
    assert town["areas"] == 8
    assert town["premises"] == sum(a["premises"] for a in town["areas_detail"])
    assert town["live"] == 1 and town["confirmed"] == 1
    assert 1500 <= town["premises"] <= 2500


def test_seeded_station_hill_is_one_pledge_short(client):
    area = client.get("/api/areas/bc-03").json()
    assert area["status"] == "gathering"
    assert area["funding_met"] and not area["take_up_met"]
    assert area["pledges_still_needed"] == 1


def test_area_streets_add_up_and_are_ranked(client):
    area = client.get("/api/areas/BC-04").json()
    assert sum(s["premises"] for s in area["streets"]) == area["premises"]
    assert sum(s["pledged"] for s in area["streets"]) == area["pledged"]
    take_ups = [s["take_up"] for s in area["streets"]]
    assert take_ups == sorted(take_ups, reverse=True)
    assert area["streets"][0]["rank"] == 1


def test_unknown_area_is_404(client):
    r = client.get("/api/areas/BC-99")
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_postcode_lookup_normalises_input(client):
    postcode = client.get("/api/areas/BC-03").json()["streets"][0]["postcode"]
    squashed = postcode.replace(" ", "").lower()
    r = client.get("/api/premises", params={"postcode": squashed}).json()
    assert r["postcode"] == postcode
    first = r["premises"][0]
    assert first["area"] == "BC-03" and "business-900" not in first["plans"]


@pytest.mark.parametrize(("postcode", "status"), [("BC1", 422), ("12345", 422), ("BC9 9ZZ", 404)])
def test_postcode_errors(client, postcode, status):
    assert client.get("/api/premises", params={"postcode": postcode}).status_code == status


def test_street_search_needs_three_letters_and_escapes_wildcards(client):
    assert client.get("/api/streets", params={"q": "ch"}).status_code == 422
    assert client.get("/api/streets", params={"q": "%%%"}).json() == []
    found = client.get("/api/streets", params={"q": "lane"}).json()
    assert found and all("lane" in s["street"].lower() for s in found)


def test_pledge_creates_and_updates_area_totals(client, free_premises):
    before = client.get("/api/areas/BC-04").json()
    pid = free_premises("BC-04")[0]
    r = client.post("/api/pledges", json=pledge_body(pid, plan="gigabit-900"))
    assert r.status_code == 201
    body = r.json()
    assert body["reference"].startswith("BF-") and len(body["withdraw_code"]) == 6
    assert body["area"]["pledged"] == before["pledged"] + 1
    assert body["triggered_build"] is None
    lookup = client.get("/api/premises", params={"postcode": before["streets"][0]["postcode"]})
    assert lookup.status_code == 200


def test_second_pledge_for_same_address_is_refused(client, free_premises):
    pid = free_premises("BC-04")[0]
    assert client.post("/api/pledges", json=pledge_body(pid)).status_code == 201
    r = client.post("/api/pledges", json=pledge_body(pid, email="other@example.org"))
    assert r.status_code == 409 and r.json()["error"] == "already_pledged"


def test_validation_messages_are_specific(client, free_premises):
    pid = free_premises("BC-04")[0]
    r = client.post("/api/pledges", json=pledge_body(pid, email="nope", consent=False, name="A"))
    assert r.status_code == 422
    message = r.json()["message"]
    assert "Tick the box" in message and "email address" in message and "name" in message


def test_business_plan_refused_for_a_home(client, free_premises):
    pid = free_premises("BC-04")[0]
    r = client.post("/api/pledges", json=pledge_body(pid, plan="business-900"))
    assert r.status_code == 422 and "business premises only" in r.json()["message"]


def test_live_area_does_not_take_pledges(client, free_premises):
    pid = free_premises("BC-01")[0]
    r = client.post("/api/pledges", json=pledge_body(pid))
    assert r.status_code == 409 and "already connected" in r.json()["message"]


def test_unknown_premise_is_404(client):
    assert client.post("/api/pledges", json=pledge_body(1)).status_code == 404


def test_idempotent_retry_replays_the_same_pledge(client, free_premises):
    pid = free_premises("BC-07")[0]
    headers = {"Idempotency-Key": "retry-test-0001"}
    first = client.post("/api/pledges", json=pledge_body(pid), headers=headers)
    again = client.post("/api/pledges", json=pledge_body(pid), headers=headers)
    assert first.status_code == again.status_code == 201
    assert first.json() == again.json()
    other = client.post("/api/pledges", json=pledge_body(pid + 1), headers=headers)
    assert other.status_code == 409 and other.json()["error"] == "idempotency_mismatch"


def test_crossing_both_thresholds_confirms_once_and_books_a_month(client, free_premises):
    free = free_premises("BC-03")
    first = client.post("/api/pledges", json=pledge_body(free[0])).json()
    event = first["triggered_build"]
    assert event == {
        "area": "BC-03",
        "build_month": "2027-01",
        "detail": event["detail"],
    }
    assert first["area"]["status"] == "confirmed"
    second = client.post("/api/pledges", json=pledge_body(free[1])).json()
    assert second["triggered_build"] is None
    months = {m["month"]: m for m in client.get("/api/schedule").json()}
    # Tannery Row already had one January slot; Station Hill took the second.
    assert months["2027-01"]["booked"] == 2
    assert [a["code"] for a in months["2027-01"]["areas"]] == ["BC-02", "BC-03"]


def test_full_month_pushes_the_build_to_the_next_one(seeded, settings, free_premises, client):
    with seeded.begin() as conn:
        conn.exec_driver_sql("UPDATE build_months SET booked = capacity WHERE month = '2027-01'")
    pid = free_premises("BC-03")[0]
    event = client.post("/api/pledges", json=pledge_body(pid)).json()["triggered_build"]
    assert event["build_month"] == "2027-02"


def test_withdraw_with_code_and_only_once(client, free_premises):
    pid = free_premises("BC-04")[0]
    made = client.post("/api/pledges", json=pledge_body(pid)).json()
    ref, code = made["reference"], made["withdraw_code"]
    wrong = client.post(f"/api/pledges/{ref}/withdraw", json={"code": "ZZZZZZ"})
    assert wrong.status_code == 401
    ok = client.post(f"/api/pledges/{ref}/withdraw", json={"code": code.lower()})
    assert ok.status_code == 200
    assert ok.json()["area"]["pledged"] == made["area"]["pledged"] - 1
    again = client.post(f"/api/pledges/{ref}/withdraw", json={"code": code})
    assert again.status_code == 409
    # The address is free again.
    assert client.post("/api/pledges", json=pledge_body(pid)).status_code == 201


def test_withdrawing_does_not_unconfirm_an_area(client):
    staff = staff_headers(client)
    seeded_ref = client.get(
        "/api/staff/pledges", params={"area": "BC-02", "page_size": 1}, headers=staff
    ).json()["items"][0]["reference"]
    r = client.post(f"/api/pledges/{seeded_ref}/withdraw", json={"code": SEED_WITHDRAW_CODE})
    assert r.status_code == 200 and r.json()["area"]["status"] == "confirmed"


def test_pledges_are_rate_limited_per_client(seeded, settings, free_premises):
    from fastapi.testclient import TestClient

    settings.pledges_per_minute = 2
    limited = TestClient(create_app(settings, seeded))
    ids = free_premises("BC-07")[:3]
    codes = [limited.post("/api/pledges", json=pledge_body(i)).status_code for i in ids]
    assert codes == [201, 201, 429]


def staff_headers(client) -> dict:
    token = client.post("/api/staff/login", json={"pin": DEV_STAFF_PIN}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_staff_api_needs_a_valid_token(client):
    assert client.get("/api/staff/pledges").status_code == 401
    bad = {"Authorization": "Bearer abc.def"}
    assert client.get("/api/staff/pledges", headers=bad).status_code == 401


def test_staff_login_locks_out_after_wrong_pins(client):
    codes = [client.post("/api/staff/login", json={"pin": "0000"}).status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_staff_pledge_list_is_paged_and_masked(client):
    headers = staff_headers(client)
    page1 = client.get(
        "/api/staff/pledges", params={"area": "BC-05", "page_size": 10}, headers=headers
    ).json()
    page2 = client.get(
        "/api/staff/pledges", params={"area": "BC-05", "page_size": 10, "page": 2}, headers=headers
    ).json()
    assert page1["total"] == client.get("/api/areas/BC-05").json()["pledged"]
    assert len(page1["items"]) == 10
    refs1 = {i["reference"] for i in page1["items"]}
    assert not refs1 & {i["reference"] for i in page2["items"]}
    assert all("***@" in i["email"] for i in page1["items"])
    bad = client.get("/api/staff/pledges", params={"status": "x"}, headers=headers)
    assert bad.status_code == 422


def test_running_totals_reconcile_after_activity(client, free_premises):
    for pid in free_premises("BC-08")[:5]:
        client.post("/api/pledges", json=pledge_body(pid))
    made = client.post("/api/pledges", json=pledge_body(free_premises("BC-08")[0])).json()
    client.post(f"/api/pledges/{made['reference']}/withdraw", json={"code": made["withdraw_code"]})
    report = client.get("/api/staff/reconcile", headers=staff_headers(client)).json()
    assert report == {"areas_checked": 8, "mismatches": [], "ok": True}


def test_timeline_running_totals_end_at_current_pledges(client):
    tl = client.get("/api/timeline").json()
    areas = {a["code"]: a for a in client.get("/api/town").json()["areas_detail"]}
    assert tl["weeks"] == sorted(tl["weeks"])
    assert all(date.fromisoformat(w).weekday() == 0 for w in tl["weeks"])
    for code, series in tl["series"].items():
        assert series == sorted(series)
        assert series[-1] == areas[code]["pledged"]


def test_league_is_ranked_by_take_up(client):
    league = client.get("/api/league").json()
    assert [r["rank"] for r in league] == sorted(r["rank"] for r in league)
    assert league[0]["code"] == "BC-01"


def test_request_id_is_echoed(client):
    r = client.get("/api/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"

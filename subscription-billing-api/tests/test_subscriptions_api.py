from datetime import date

from .conftest import invoices, make_customer, run_billing, subscribe


def test_paid_plan_bills_first_period_in_advance_with_uk_vat(client):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    assert sub["status"] == "active"
    assert (sub["current_period_start"], sub["current_period_end"]) == ("2026-03-01", "2026-04-01")
    [inv] = invoices(client, customer["id"])
    assert inv["number"] == "INV-2026-000001"
    assert (inv["subtotal_pence"], inv["vat_pence"], inv["total_pence"]) == (4900, 980, 5880)
    assert inv["status"] == "paid" and inv["attempt_count"] == 1
    assert inv["lines"][0]["description"] == "Team plan, 01 Mar 2026 to 31 Mar 2026"


def test_customers_outside_the_uk_pay_no_vat(client):
    customer = make_customer(client, country="US")
    subscribe(client, customer["id"], "team")
    assert invoices(client, customer["id"])[0]["total_pence"] == 4900


def test_trial_converts_to_paid_when_billing_runs(client, clock):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "starter")
    assert sub["status"] == "trialing" and sub["trial_end"] == "2026-03-15"
    assert invoices(client, customer["id"]) == []
    assert run_billing(client, clock, date(2026, 3, 14)) == {}
    actions = run_billing(client, clock, date(2026, 3, 15))
    assert actions["trials_converted"] == 1
    sub = client.get(f"/subscriptions/{sub['id']}").json()
    assert sub["status"] == "active"
    assert (sub["current_period_start"], sub["current_period_end"]) == ("2026-03-15", "2026-04-15")
    assert invoices(client, customer["id"])[0]["total_pence"] == 2280


def test_one_live_subscription_per_customer(client):
    customer = make_customer(client)
    subscribe(client, customer["id"], "team")
    resp = client.post("/subscriptions", json={"customer_id": customer["id"], "plan_code": "business"})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "subscription_exists"
    missing = client.post("/subscriptions", json={"customer_id": 999, "plan_code": "team"})
    assert missing.status_code == 404
    bad_plan = client.post("/subscriptions", json={"customer_id": customer["id"], "plan_code": "gold"})
    assert bad_plan.status_code == 404


def test_idempotency_key_replays_instead_of_billing_twice(client, gateway):
    customer = make_customer(client)
    body = {"customer_id": customer["id"], "plan_code": "team"}
    first = client.post("/subscriptions", json=body, headers={"Idempotency-Key": "k1"})
    retry = client.post("/subscriptions", json=body, headers={"Idempotency-Key": "k1"})
    assert first.status_code == retry.status_code == 201
    assert retry.json() == first.json()
    assert retry.headers["Idempotent-Replayed"] == "true"
    assert len(gateway.charges) == 1
    other = client.post(
        "/subscriptions", json={**body, "plan_code": "business"}, headers={"Idempotency-Key": "k1"}
    )
    assert other.status_code == 422
    assert other.json()["error"]["code"] == "idempotency_conflict"


def test_upgrade_mid_period_is_prorated_by_day(client, clock):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    clock.today = date(2026, 3, 17)  # 15 of 31 days left
    resp = client.post(f"/subscriptions/{sub['id']}/change-plan", json={"plan_code": "business"})
    assert resp.status_code == 200
    inv = resp.json()["invoice"]
    assert [line["amount_pence"] for line in inv["lines"]] == [-2371, 6242]
    assert (inv["subtotal_pence"], inv["vat_pence"], inv["total_pence"]) == (3871, 774, 4645)
    assert inv["reason"] == "subscription_update" and inv["status"] == "paid"
    assert resp.json()["subscription"]["plan_code"] == "business"


def test_downgrade_becomes_credit_used_on_the_next_invoice(client, clock):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "business")
    clock.today = date(2026, 3, 17)
    resp = client.post(f"/subscriptions/{sub['id']}/change-plan", json={"plan_code": "team"})
    assert resp.json()["invoice"] is None
    assert client.get(f"/customers/{customer['id']}").json()["credit_balance_pence"] == 3871
    run_billing(client, clock, date(2026, 4, 1))
    renewal = invoices(client, customer["id"])[-1]
    assert (renewal["subtotal_pence"], renewal["credit_applied_pence"]) == (4900, 3871)
    assert (renewal["vat_pence"], renewal["total_pence"]) == (206, 1235)
    assert client.get(f"/customers/{customer['id']}").json()["credit_balance_pence"] == 0


def test_plan_change_rules(client, clock):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    url = f"/subscriptions/{sub['id']}/change-plan"
    assert client.post(url, json={"plan_code": "team"}).json()["error"]["code"] == "same_plan"
    assert client.post(url, json={"plan_code": "team-annual"}).json()["error"]["code"] == "interval_mismatch"
    clock.today = date(2026, 4, 2)
    assert client.post(url, json={"plan_code": "business"}).json()["error"]["code"] == "billing_run_required"


def test_trial_plan_change_has_no_proration(client):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "starter")
    resp = client.post(f"/subscriptions/{sub['id']}/change-plan", json={"plan_code": "team"})
    assert resp.json()["invoice"] is None
    assert resp.json()["subscription"]["status"] == "trialing"


def test_cancel_at_period_end_stops_renewal(client, clock):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    resp = client.post(f"/subscriptions/{sub['id']}/cancel")
    assert resp.json()["cancel_at_period_end"] is True and resp.json()["status"] == "active"
    run_billing(client, clock, date(2026, 4, 1))
    sub = client.get(f"/subscriptions/{sub['id']}").json()
    assert (sub["status"], sub["canceled_on"], sub["cancel_reason"]) == (
        "canceled",
        "2026-04-01",
        "customer_request",
    )
    assert len(invoices(client, customer["id"])) == 1
    again = client.post(f"/subscriptions/{sub['id']}/cancel")
    assert again.json()["error"]["code"] == "subscription_canceled"
    change = client.post(f"/subscriptions/{sub['id']}/change-plan", json={"plan_code": "business"})
    assert change.json()["error"]["code"] == "subscription_canceled"
    # A canceled customer may subscribe again.
    assert subscribe(client, customer["id"], "business")["status"] == "active"


def test_immediate_cancel(client):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    resp = client.post(f"/subscriptions/{sub['id']}/cancel?at_period_end=false")
    assert resp.json()["status"] == "canceled" and resp.json()["canceled_on"] == "2026-03-01"

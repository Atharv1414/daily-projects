import json
from datetime import date

from subscription_billing.webhooks import verify

from .conftest import invoices, make_customer, run_billing, subscribe


def test_month_end_anchor_renews_on_the_last_day_then_back_to_the_31st(client, clock):
    clock.today = date(2026, 1, 31)
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    assert sub["current_period_end"] == "2026-02-28"
    run_billing(client, clock, date(2026, 3, 31))  # catches up two renewals in order
    periods = [(i["period_start"], i["period_end"]) for i in invoices(client, customer["id"])]
    assert periods == [
        ("2026-01-31", "2026-02-28"),
        ("2026-02-28", "2026-03-31"),
        ("2026-03-31", "2026-04-30"),
    ]


def test_billing_run_is_idempotent(client, clock):
    customer = make_customer(client)
    subscribe(client, customer["id"], "team")
    assert run_billing(client, clock, date(2026, 4, 1)) == {
        "invoices_issued": 1,
        "payments_succeeded": 1,
        "renewals": 1,
    }
    assert run_billing(client, clock, date(2026, 4, 1)) == {}
    assert len(invoices(client, customer["id"])) == 2


def test_billing_cannot_run_ahead_of_today(client):
    resp = client.post("/billing/run?as_of=2026-03-02")
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "future_date"


def test_dunning_retries_on_schedule_then_writes_off_and_cancels(client, clock):
    customer = make_customer(client, payment_method="pm_card_declined")
    sub = subscribe(client, customer["id"], "team")
    [inv] = invoices(client, customer["id"])
    assert (inv["status"], inv["next_attempt_date"]) == ("open", "2026-03-04")
    assert client.get(f"/subscriptions/{sub['id']}").json()["status"] == "past_due"

    actions = run_billing(client, clock, date(2026, 3, 20))
    assert actions["retries"] == 3 and actions["written_off"] == 1
    [inv] = invoices(client, customer["id"])
    assert (inv["status"], inv["attempt_count"], inv["last_decline_code"]) == (
        "uncollectible",
        4,
        "card_declined",
    )
    sub = client.get(f"/subscriptions/{sub['id']}").json()
    assert (sub["status"], sub["canceled_on"], sub["cancel_reason"]) == (
        "canceled",
        "2026-03-16",
        "payment_failed",
    )

    failed = client.get("/events?type=invoice.payment_failed").json()
    assert [json.loads(e["payload"])["attempt"] for e in failed] == [1, 2, 3, 4]
    assert [e["occurred_on"] for e in failed] == ["2026-03-01", "2026-03-04", "2026-03-09", "2026-03-16"]


def test_insufficient_funds_recovers_during_dunning(client, clock):
    customer = make_customer(client, payment_method="pm_card_insufficient_funds")
    sub = subscribe(client, customer["id"], "team")
    run_billing(client, clock, date(2026, 3, 10))
    [inv] = invoices(client, customer["id"])
    assert (inv["status"], inv["attempt_count"], inv["paid_date"]) == ("paid", 3, "2026-03-09")
    assert client.get(f"/subscriptions/{sub['id']}").json()["status"] == "active"
    assert client.get("/reports/summary").json()["invoices_recovered_by_dunning"] == 1


def test_customer_can_pay_now_after_updating_their_card(client, clock):
    customer = make_customer(client, payment_method="pm_card_declined")
    sub = subscribe(client, customer["id"], "team")
    [inv] = invoices(client, customer["id"])
    clock.today = date(2026, 3, 2)
    refused = client.post(f"/invoices/{inv['id']}/pay")
    assert refused.status_code == 402
    assert (
        client.get(f"/invoices/{inv['id']}").json()["next_attempt_date"] == "2026-03-04"
    )  # schedule unchanged

    client.patch(f"/customers/{customer['id']}", json={"payment_method": "pm_card_ok"})
    paid = client.post(f"/invoices/{inv['id']}/pay").json()
    assert (paid["status"], paid["paid_date"], paid["next_attempt_date"]) == ("paid", "2026-03-02", None)
    assert client.get(f"/subscriptions/{sub['id']}").json()["status"] == "active"
    assert client.post(f"/invoices/{inv['id']}/pay").json()["error"]["code"] == "invoice_not_open"
    assert client.post("/invoices/999/pay").status_code == 404


def test_past_due_subscription_cannot_change_plan(client):
    customer = make_customer(client, payment_method="pm_card_declined")
    sub = subscribe(client, customer["id"], "team")
    resp = client.post(f"/subscriptions/{sub['id']}/change-plan", json={"plan_code": "business"})
    assert resp.json()["error"]["code"] == "subscription_past_due"


def test_events_are_signed_ordered_and_pageable(client, settings):
    customer = make_customer(client)
    subscribe(client, customer["id"], "team")
    events = client.get("/events").json()
    assert [e["type"] for e in events] == ["invoice.created", "invoice.paid", "subscription.created"]
    assert all(verify(settings.webhook_secret, e["payload"], e["signature"]) for e in events)
    rest = client.get(f"/events?after_id={events[0]['id']}&limit=1").json()
    assert [e["type"] for e in rest] == ["invoice.paid"]


def test_summary_report_mrr_and_cash(client, clock):
    for plan in ("team", "business", "team-annual"):
        subscribe(client, make_customer(client)["id"], plan)
    subscribe(client, make_customer(client)["id"], "starter")  # trialing: not in MRR yet
    report = client.get("/reports/summary").json()
    assert report["mrr_pence"] == 4900 + 12900 + round(49000 / 12)
    assert report["arr_pence"] == report["mrr_pence"] * 12
    assert report["subscriptions"] == {"trialing": 1, "active": 3, "past_due": 0, "canceled": 0}
    assert report["collected_pence"] == round((4900 + 12900 + 49000) * 1.2)
    assert report["vat_collected_pence"] == (4900 + 12900 + 49000) // 5
    assert report["outstanding_pence"] == report["written_off_pence"] == 0


def test_cancelling_a_past_due_subscription_stops_dunning(client, clock, gateway):
    customer = make_customer(client, payment_method="pm_card_declined")
    sub = subscribe(client, customer["id"], "team")
    client.post(f"/subscriptions/{sub['id']}/cancel?at_period_end=false")
    charges = len(gateway.charges)
    assert "retries" not in run_billing(client, clock, date(2026, 4, 20))
    assert len(gateway.charges) == charges
    [inv] = invoices(client, customer["id"])
    assert (inv["status"], inv["next_attempt_date"]) == ("open", None)
    assert client.get("/reports/summary").json()["outstanding_pence"] == inv["total_pence"]
    # The debt can still be settled by hand after a card update.
    client.patch(f"/customers/{customer['id']}", json={"payment_method": "pm_card_ok"})
    assert client.post(f"/invoices/{inv['id']}/pay").json()["status"] == "paid"

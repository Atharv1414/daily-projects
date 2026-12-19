"""Shared fixtures: an app on in-memory SQLite with a movable clock and the fake gateway."""

from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient

from subscription_billing.clock import FixedClock
from subscription_billing.config import Settings
from subscription_billing.gateway import FakeGateway
from subscription_billing.main import create_app

API_KEY = "test-api-key"
HEADERS = {"X-API-Key": API_KEY}
START = date(2026, 3, 1)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(START)


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def settings() -> Settings:
    return Settings(database_url="sqlite://", api_key=API_KEY, webhook_secret="whsec_test")


@pytest.fixture
def app(settings: Settings, clock: FixedClock, gateway: FakeGateway):
    app = create_app(settings, clock, gateway)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app) -> TestClient:
    client = TestClient(app)
    client.headers.update(HEADERS)
    for plan in (
        {"code": "starter", "name": "Starter", "amount_pence": 1900, "interval": "month", "trial_days": 14},
        {"code": "team", "name": "Team", "amount_pence": 4900, "interval": "month"},
        {"code": "business", "name": "Business", "amount_pence": 12900, "interval": "month"},
        {"code": "team-annual", "name": "Team (annual)", "amount_pence": 49000, "interval": "year"},
    ):
        assert client.post("/plans", json=plan).status_code == 201
    return client


_counter = {"n": 0}


def make_customer(client: TestClient, payment_method: str = "pm_card_ok", country: str = "GB") -> dict:
    _counter["n"] += 1
    body = {
        "name": f"Acme {_counter['n']} Ltd",
        "email": f"Finance{_counter['n']}@Acme.example",
        "country": country,
        "payment_method": payment_method,
    }
    resp = client.post("/customers", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def subscribe(client: TestClient, customer_id: int, plan_code: str, **headers: str) -> dict:
    resp = client.post(
        "/subscriptions", json={"customer_id": customer_id, "plan_code": plan_code}, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def invoices(client: TestClient, customer_id: int) -> list[dict]:
    resp = client.get(f"/customers/{customer_id}/invoices")
    assert resp.status_code == 200
    return resp.json()


def run_billing(client: TestClient, clock: FixedClock, day: date) -> dict:
    clock.today = day
    resp = client.post("/billing/run")
    assert resp.status_code == 200, resp.text
    return resp.json()["actions"]

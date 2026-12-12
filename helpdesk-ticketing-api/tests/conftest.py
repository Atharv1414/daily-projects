from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from helpdesk_api import services
from helpdesk_api.clock import FakeClock
from helpdesk_api.config import Settings
from helpdesk_api.main import create_app

LONDON = ZoneInfo("Europe/London")
PASSWORD = "correct-horse-battery"


def london(*args: int) -> datetime:
    return datetime(*args, tzinfo=LONDON)


@pytest.fixture
def clock() -> FakeClock:
    # Monday 7 December 2026, 10:00 in London (GMT, so also 10:00 UTC).
    return FakeClock(london(2026, 12, 7, 10, 0))


@pytest.fixture
def app(clock):
    settings = Settings(
        database_url="sqlite://",
        jwt_secret="test-secret-that-is-at-least-32-bytes",
        password_iterations=1_000,
        token_ttl_minutes=30 * 24 * 60,
    )
    app = create_app(settings, clock=clock)
    with app.state.session_factory.begin() as session:
        now = clock.now()
        kw = {"password": PASSWORD, "now": now, "iterations": 1_000}
        services.register_user(session, email="admin@corp.co.uk", name="Ada Admin", role="admin", **kw)
        services.register_user(
            session, email="ivy@corp.co.uk", name="Ivy", role="agent", team="identity", **kw
        )
        services.register_user(
            session, email="ian@corp.co.uk", name="Ian", role="agent", team="identity", **kw
        )
        services.register_user(
            session, email="dev@corp.co.uk", name="Dev", role="agent", team="desktop", **kw
        )
        services.register_user(session, email="rita@corp.co.uk", name="Rita Requester", **kw)
        services.register_user(session, email="sam@corp.co.uk", name="Sam Requester", **kw)
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def auth(client: TestClient, email: str) -> dict[str, str]:
    r = client.post("/auth/token", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def rita(client):
    return auth(client, "rita@corp.co.uk")


@pytest.fixture
def sam(client):
    return auth(client, "sam@corp.co.uk")


@pytest.fixture
def ivy(client):
    return auth(client, "ivy@corp.co.uk")


@pytest.fixture
def admin(client):
    return auth(client, "admin@corp.co.uk")


def raise_ticket(client, headers, **overrides) -> dict:
    body = {
        "subject": "Locked out of my account",
        "description": "Password expired overnight.",
        "category": "access",
        "impact": "medium",
        "urgency": "medium",
        **overrides,
    }
    r = client.post("/tickets", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def etag(client, headers, ticket_id: int) -> str:
    return client.get(f"/tickets/{ticket_id}", headers=headers).headers["ETag"]

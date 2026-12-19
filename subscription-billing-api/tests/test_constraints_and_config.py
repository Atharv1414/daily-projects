from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from subscription_billing.config import DEV_API_KEY, Settings
from subscription_billing.models import Subscription

from .conftest import make_customer, subscribe


def test_database_backstops_one_live_subscription_per_customer(client, app):
    customer = make_customer(client)
    sub = subscribe(client, customer["id"], "team")
    session = app.state.session_factory()
    existing = session.get(Subscription, sub["id"])
    session.add(
        Subscription(
            customer_id=customer["id"],
            plan_id=existing.plan_id,
            status="active",
            anchor_day=1,
            current_period_start=date(2026, 3, 1),
            current_period_end=date(2026, 4, 1),
            created_on=date(2026, 3, 1),
        )
    )
    with pytest.raises(IntegrityError):
        session.commit()
    session.close()


def test_settings_from_environment(monkeypatch):
    monkeypatch.setenv("BILLING_API_KEY", "live-key")
    monkeypatch.delenv("BILLING_DATABASE_URL", raising=False)
    settings = Settings.from_env()
    assert settings.api_key == "live-key"
    assert settings.database_url == "sqlite:///billing.db"
    assert settings.retry_days == (3, 5, 7)
    assert Settings().api_key == DEV_API_KEY

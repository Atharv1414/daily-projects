from __future__ import annotations

import os
import random
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from hestray_api.app import create_app
from hestray_api.bookings import open_days
from hestray_api.config import Settings
from hestray_api.db import drop_all, make_engine, migrate

ON_MYSQL = os.environ.get("DATABASE_URL", "").startswith("mysql")
NOW = datetime(2027, 5, 12, 9, 0)
SAILING = "270513-1"  # Thursday 07:15, outward


def pytest_collection_modifyitems(items):
    if ON_MYSQL:
        return
    skip = pytest.mark.skip(reason="needs DATABASE_URL pointing at MySQL")
    for item in items:
        if "mysql" in item.keywords:
            item.add_marker(skip)


class Clock:
    now = NOW

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(clock) -> Settings:
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite://"),
        clock=clock,
        log_level="WARNING",
        random=random.Random(3),
    )


@pytest.fixture
def engine(settings):
    engine = make_engine(settings.database_url)
    drop_all(engine)
    migrate(engine)
    open_days(engine, NOW.date(), 7)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine, settings) -> TestClient:
    return TestClient(create_app(settings, engine))


def booking(vehicle=("car", 450, 165), origin="KIL", destination="HES", **extra) -> dict:
    body = {
        "sailing": SAILING,
        "origin": origin,
        "destination": destination,
        "passengers": 1,
        "vehicle": None,
        "name": "Sam Example",
        "email": "sam@example.org",
    }
    if vehicle:
        body["vehicle"] = dict(zip(("type", "length_cm", "height_cm"), vehicle, strict=True))
    return body | extra


@pytest.fixture
def book(client):
    """Posts a booking with a new key each time and returns the response."""
    count = iter(range(10_000))

    def send(*args, key: str | None = None, **kwargs):
        headers = {"Idempotency-Key": key or f"test-key-{next(count)}"}
        return client.post("/api/bookings", json=booking(*args, **kwargs), headers=headers)

    return send

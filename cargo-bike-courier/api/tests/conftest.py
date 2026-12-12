from __future__ import annotations

import os
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from cargo_bike_courier.app import create_app
from cargo_bike_courier.config import Settings
from cargo_bike_courier.db import drop_all, make_engine, migrate
from cargo_bike_courier.seed import seed

NOW = datetime(2026, 12, 12, 10, 40)  # Saturday morning, as in the contract


class Clock:
    """A clock tests can move forward."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def pytest_collection_modifyitems(config, items):
    if os.environ.get("DATABASE_URL", "").startswith("mysql"):
        return
    skip = pytest.mark.skip(reason="needs DATABASE_URL pointing at MySQL")
    for item in items:
        if "mysql" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def clock() -> Clock:
    return Clock(NOW)


@pytest.fixture
def settings(clock) -> Settings:
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite:///:memory:"),
        clock=clock,
        log_level="WARNING",
    )


@pytest.fixture
def engine(settings):
    eng = make_engine(settings.database_url)
    if eng.dialect.name != "sqlite":
        drop_all(eng)
        with eng.begin() as conn:
            conn.exec_driver_sql("DROP TABLE IF EXISTS schema_migrations")
    migrate(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def empty_engine(engine):
    """Migrated, riders only: no jobs, so capacity maths is easy to follow."""
    from cargo_bike_courier.db import riders
    from cargo_bike_courier.security import hash_pin

    with engine.begin() as conn:
        for i, (name, bike) in enumerate([("Ana Test", "two_wheel"), ("Bo Test", "trike")]):
            salt = f"{i:032x}"
            conn.execute(
                riders.insert().values(
                    name=name, bike=bike, pin_salt=salt, pin_hash=hash_pin("1357", salt)
                )
            )
    return engine


@pytest.fixture
def seeded(engine, settings):
    seed(engine, settings)
    return engine


@pytest.fixture
def client(seeded, settings) -> TestClient:
    return TestClient(create_app(settings, seeded))


@pytest.fixture
def rider_auth(client):
    def login(name_prefix: str = "Tom") -> dict[str, str]:
        riders = client.get("/api/riders").json()
        rider = next(r for r in riders if r["name"].startswith(name_prefix))
        token = client.post(
            "/api/riders/login", json={"rider_id": rider["id"], "pin": "2468"}
        ).json()["token"]
        return {"Authorization": f"Bearer {token}"}

    return login

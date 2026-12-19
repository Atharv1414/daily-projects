from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from brindlecombe_fibre.app import create_app
from brindlecombe_fibre.config import Settings
from brindlecombe_fibre.db import drop_all, make_engine, migrate
from brindlecombe_fibre.seed import SEED_TODAY, seed


def pytest_collection_modifyitems(config, items):
    if os.environ.get("DATABASE_URL", "").startswith("mysql"):
        return
    skip = pytest.mark.skip(reason="needs DATABASE_URL pointing at MySQL")
    for item in items:
        if "mysql" in item.keywords:
            item.add_marker(skip)


class Clock:
    def __init__(self) -> None:
        self.today = SEED_TODAY

    def __call__(self):
        return self.today


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(clock) -> Settings:
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite://"),
        clock=clock,
        log_level="WARNING",
        pledges_per_minute=50,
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
def seeded(engine, settings):
    seed(engine, settings)
    return engine


@pytest.fixture
def client(seeded, settings) -> TestClient:
    return TestClient(create_app(settings, seeded))


@pytest.fixture
def free_premises(client):
    """Unpledged home premises in an area, as a function of the area code."""

    def find(code: str, kind: str = "home") -> list[int]:
        out = []
        for street in client.get(f"/api/areas/{code}").json()["streets"]:
            lookup = client.get("/api/premises", params={"postcode": street["postcode"]}).json()
            out += [p["id"] for p in lookup["premises"] if not p["pledged"] and p["kind"] == kind]
        return out

    return find


def pledge_body(premise_id: int, **overrides) -> dict:
    body = {
        "premise_id": premise_id,
        "plan": "town-500",
        "name": "Test Person",
        "email": f"t{premise_id}@example.org",
        "consent": True,
    }
    return body | overrides

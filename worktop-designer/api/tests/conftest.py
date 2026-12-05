from __future__ import annotations

import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

from worktop_designer.app import create_app
from worktop_designer.config import Settings
from worktop_designer.db import drop_all, make_engine, migrate
from worktop_designer.seed import seed

TODAY = date(2026, 12, 7)


def pytest_collection_modifyitems(config, items):
    if os.environ.get("DATABASE_URL", "").startswith("mysql"):
        return
    skip = pytest.mark.skip(reason="needs DATABASE_URL pointing at MySQL")
    for item in items:
        if "mysql" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite:///:memory:"),
        today=TODAY,
        lead_weeks=2,
        weekly_capacity_tenths=1100,
        log_level="WARNING",
    )


@pytest.fixture
def engine(settings):
    eng = make_engine(settings.database_url)
    if eng.dialect.name != "sqlite":
        drop_all(eng)
    migrate(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def seeded(engine, settings):
    seed(engine, settings, TODAY)
    return engine


@pytest.fixture
def client(seeded, settings) -> TestClient:
    return TestClient(create_app(settings, seeded))

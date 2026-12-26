from __future__ import annotations

import os
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from wrenfield_hearing.app import create_app
from wrenfield_hearing.booking import LONDON, Desk, Person
from wrenfield_hearing.config import Settings
from wrenfield_hearing.db import drop_all, make_engine, migrate

PERSON = Person("Ada Finch", "ada@example.com", "07700 900123")


def pytest_collection_modifyitems(items):
    if os.environ.get("DATABASE_URL", "").startswith("mysql"):
        return
    for item in items:
        if "mysql" in item.keywords:
            item.add_marker(pytest.mark.skip(reason="needs DATABASE_URL pointing at MySQL"))


class Clock:
    """Friday 8 January 2027, ten in the morning, until a test moves it."""

    def __init__(self) -> None:
        self.time = datetime(2027, 1, 8, 10, 0, tzinfo=LONDON)

    def __call__(self) -> datetime:
        return self.time

    def advance(self, **delta) -> None:
        self.time += timedelta(**delta)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings() -> Settings:
    url = os.environ.get("DATABASE_URL", "sqlite:///:memory:")
    return Settings(database_url=url, code_secret="tests", log_level="WARNING")


@pytest.fixture
def engine(settings):
    engine = make_engine(settings.database_url)
    drop_all(engine)
    migrate(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def desk(engine, settings, clock) -> Desk:
    return Desk(engine, settings, clock)


@pytest.fixture
def client(engine, settings, clock) -> TestClient:
    return TestClient(create_app(settings, engine, clock))

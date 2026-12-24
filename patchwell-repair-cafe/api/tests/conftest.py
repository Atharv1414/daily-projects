import os
import uuid

import mongomock
import pytest
from fastapi.testclient import TestClient

from patchwell_repairs.app import create_app
from patchwell_repairs.config import DEMO_BENCH_TOKEN, DEMO_NOW, Clock, Settings
from patchwell_repairs.db import migrate

BENCH = {"Authorization": f"Bearer {DEMO_BENCH_TOKEN}"}
TODAY = "2027-01-09"
NEXT = "2027-01-23"


def request_body(**changes) -> dict:
    return {
        "session": NEXT,
        "item": "toaster",
        "part": "lever",
        "start": None,
        "name": "Marguerite",
        "note": "",
        **changes,
    }


@pytest.fixture(scope="session")
def client() -> TestClient:
    """Read-only tests share one seeded in-memory app."""
    return TestClient(create_app(Settings(mongo_url=None, log_level="WARNING")))


@pytest.fixture
def clock() -> Clock:
    return Clock(DEMO_NOW)


@pytest.fixture
def fresh(clock) -> TestClient:
    """Tests that write get their own seeded database and a clock they can move."""
    return TestClient(create_app(Settings(mongo_url=None, log_level="WARNING"), clock))


@pytest.fixture
def db():
    database = mongomock.MongoClient(tz_aware=True)["unit"]
    migrate(database)
    return database


@pytest.fixture
def mongo_db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("set MONGO_URL to run tests against a real MongoDB server")
    from pymongo import MongoClient

    connection = MongoClient(url, serverSelectionTimeoutMS=5000, tz_aware=True)
    name = f"patchwell_test_{uuid.uuid4().hex[:8]}"
    database = connection[name]
    migrate(database)
    yield database
    connection.drop_database(name)
    connection.close()


def pytest_collection_modifyitems(config, items):
    if os.environ.get("MONGO_URL"):
        return
    skip = pytest.mark.skip(reason="needs MONGO_URL")
    for item in items:
        if "mongo" in item.keywords:
            item.add_marker(skip)

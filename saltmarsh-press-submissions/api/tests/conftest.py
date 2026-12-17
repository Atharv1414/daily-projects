import os
import uuid

import mongomock
import pytest
from fastapi.testclient import TestClient

from saltmarsh_submissions.app import create_app
from saltmarsh_submissions.cli import sample_submission
from saltmarsh_submissions.config import (
    DEMO_EDITOR_TOKEN,
    DEMO_NOW,
    DEMO_READER_TOKEN,
    DEMO_SECOND_READER_TOKEN,
    Clock,
    Settings,
)
from saltmarsh_submissions.db import migrate

READER = {"Authorization": f"Bearer {DEMO_READER_TOKEN}"}
SECOND = {"Authorization": f"Bearer {DEMO_SECOND_READER_TOKEN}"}
EDITOR = {"Authorization": f"Bearer {DEMO_EDITOR_TOKEN}"}
SCORES = {"voice": 4, "premise": 4, "prose": 3, "fit": 4}


@pytest.fixture(scope="session")
def client() -> TestClient:
    """Read-only tests share one seeded in-memory app."""
    return TestClient(create_app(Settings(mongo_url=None, log_level="WARNING")))


@pytest.fixture
def fresh() -> TestClient:
    """Tests that write get their own seeded database and a clock they can move."""
    clock = Clock(DEMO_NOW)
    app = create_app(Settings(mongo_url=None, log_level="WARNING"), clock)
    return TestClient(app)


@pytest.fixture
def db():
    database = mongomock.MongoClient(tz_aware=True)["unit"]
    migrate(database)
    return database


@pytest.fixture
def submission() -> dict:
    return sample_submission()


@pytest.fixture
def mongo_db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("set MONGO_URL to run tests against a real MongoDB server")
    from pymongo import MongoClient

    connection = MongoClient(url, serverSelectionTimeoutMS=5000, tz_aware=True)
    name = f"saltmarsh_test_{uuid.uuid4().hex[:8]}"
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

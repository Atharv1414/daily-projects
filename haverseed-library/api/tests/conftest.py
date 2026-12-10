import os
import uuid
from datetime import date

import mongomock
import pytest
from fastapi.testclient import TestClient

from haverseed_library.app import create_app
from haverseed_library.config import (
    DEMO_LIBRARIAN_CARD,
    DEMO_MEMBER_CARD,
    DEMO_NEW_CARD,
    DEMO_TODAY,
    Settings,
)
from haverseed_library.db import migrate
from haverseed_library.lending import Lending

MEMBER = {"Authorization": f"Bearer {DEMO_MEMBER_CARD}"}
NEW = {"Authorization": f"Bearer {DEMO_NEW_CARD}"}
DESK = {"Authorization": f"Bearer {DEMO_LIBRARIAN_CARD}"}
TODAY = DEMO_TODAY
ANN = {"_id": "A", "name": "Ann", "garden": "Ann's garden", "role": "member"}


@pytest.fixture(scope="session")
def client() -> TestClient:
    """Read-only tests share one seeded in-memory app."""
    return TestClient(create_app(Settings(log_level="WARNING")))


@pytest.fixture
def fresh() -> TestClient:
    """Tests that write get their own seeded database."""
    return TestClient(create_app(Settings(log_level="WARNING")))


@pytest.fixture
def db():
    database = mongomock.MongoClient()["unit"]
    migrate(database)
    return database


@pytest.fixture
def mongo_db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("set MONGO_URL to run tests against a real MongoDB server")
    from pymongo import MongoClient

    connection = MongoClient(url, serverSelectionTimeoutMS=5000)
    name = f"haverseed_test_{uuid.uuid4().hex[:8]}"
    database = connection[name]
    migrate(database)
    yield database
    connection.drop_database(name)
    connection.close()


def add_variety(db, slug="test-bean", **changes):
    db.varieties.insert_one(
        {
            "_id": slug,
            "name": slug.replace("-", " ").title(),
            "crop": "Climbing bean",
            "pollination": "self",
            "isolation_m": 5,
            "min_plants": 6,
            "half_life": 5.0,
            **changes,
        }
    )
    return slug


def add_batch(db, batch_id, parent=None, variety="test-bean", packets=1, **changes):
    above = db.batches.find_one({"_id": parent}) if parent else None
    db.batches.insert_one(
        {
            "_id": batch_id,
            "variety": variety,
            "parent": parent,
            "generation": above["generation"] + 1 if above else 0,
            "harvested": "2026-10-01",
            "garden": f"Garden of {batch_id}",
            "packets": packets,
            "status": "shelf",
            "tests": [{"on": "2026-11-01", "sown": 50, "sprouted": 45}],
            **changes,
        }
    )
    return batch_id


def desk(db, limit=6, today: date = TODAY) -> Lending:
    return Lending(db, today, limit)


def pytest_collection_modifyitems(config, items):
    if os.environ.get("MONGO_URL"):
        return
    skip = pytest.mark.skip(reason="needs MONGO_URL")
    for item in items:
        if "mongo" in item.keywords:
            item.add_marker(skip)

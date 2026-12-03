import os
import uuid
from datetime import date

import mongomock
import pytest
from fastapi.testclient import TestClient

from wendlecombe_food_bank.app import create_app
from wendlecombe_food_bank.config import (
    DEMO_COORDINATOR_TOKEN,
    DEMO_TODAY,
    DEMO_VOLUNTEER_TOKEN,
    Settings,
)
from wendlecombe_food_bank.db import migrate
from wendlecombe_food_bank.inventory import Inventory
from wendlecombe_food_bank.models import DonationIn
from wendlecombe_food_bank.parcels import ParcelService

VOLUNTEER = {"Authorization": f"Bearer {DEMO_VOLUNTEER_TOKEN}"}
COORDINATOR = {"Authorization": f"Bearer {DEMO_COORDINATOR_TOKEN}"}
TODAY = DEMO_TODAY


@pytest.fixture(scope="session")
def client() -> TestClient:
    """Read-only tests share one seeded in-memory app."""
    return TestClient(create_app(Settings(log_level="WARNING")))


@pytest.fixture
def fresh_client() -> TestClient:
    """Tests that write get their own seeded database."""
    return TestClient(create_app(Settings(log_level="WARNING")))


@pytest.fixture
def db():
    """An empty, migrated in-memory database for unit tests."""
    database = mongomock.MongoClient()["unit"]
    migrate(database)
    return database


def donate(db, lines, today: date = TODAY, key: str | None = None, source: str = "public"):
    payload = DonationIn(source=source, donor="Test donor", lines=lines)
    return Inventory(db).receive(payload, today, key)


def add_voucher(
    db,
    code="WFB-AAAA-BBBB",
    household="H0001",
    adults=1,
    children=0,
    diets=(),
    issued="2026-12-01",
    expires="2026-12-15",
    status="issued",
    **extra,
):
    db.vouchers.insert_one(
        {
            "_id": code,
            "agency": "Test agency",
            "household_ref": household,
            "issued_on": issued,
            "expires_on": expires,
            "status": status,
            "adults": adults,
            "children": children,
            "diets": list(diets),
            **extra,
        }
    )
    return code


def service(db) -> ParcelService:
    return ParcelService(db, redemptions_before_review=3, window_days=182)


def stock_everything(db, quantity=50, best_before="2027-06-01"):
    """One batch of every product, so a standard parcel can always be filled."""
    from wendlecombe_food_bank.catalogue import ITEMS

    lines = [{"sku": i.sku, "quantity": quantity, "best_before": best_before} for i in ITEMS]
    return donate(db, lines, source="business")


@pytest.fixture
def mongo_db():
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("set MONGO_URL to run tests against a real MongoDB server")
    from pymongo import MongoClient

    client = MongoClient(url, serverSelectionTimeoutMS=5000)
    name = f"wfb_test_{uuid.uuid4().hex[:8]}"
    database = client[name]
    migrate(database)
    yield database
    client.drop_database(name)
    client.close()


def pytest_collection_modifyitems(config, items):
    if os.environ.get("MONGO_URL"):
        return
    skip = pytest.mark.skip(reason="needs MONGO_URL")
    for item in items:
        if "mongo" in item.keywords:
            item.add_marker(skip)

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from stillwater_api.config import Settings
from stillwater_api.contract import get_contract
from stillwater_api.db import ensure_schema, make_client, seed
from stillwater_api.service import StudioService

CONTRACT_DIR = Path(__file__).resolve().parents[2] / "contract"


@pytest.fixture(scope="session")
def contract():
    return get_contract()


@pytest.fixture(scope="session")
def firing_cases() -> dict[str, Any]:
    """The shared fixtures the website's tests read as well."""
    return json.loads((CONTRACT_DIR / "firing-cases.json").read_text(encoding="utf-8"))


@pytest.fixture
def settings() -> Settings:
    return Settings(
        mongo_url=os.environ.get("MONGO_URL") or None,
        database="stillwater_test",
        staff_key_sha256=(
            # sha256("open-sesame")
            "d7ecdf25eaf3deba0f2628771dbdd22d4138ab6cf38f91ed02a2ca0dec7c8ab7"
        ),
        page_size=20,
        max_page_size=100,
    )


@pytest.fixture
def database(settings: Settings, contract):
    client = make_client(settings)
    name = f"{settings.database}_{os.getpid()}"
    client.drop_database(name)
    database = client[name]
    ensure_schema(database, real_server=settings.has_real_mongo)
    seed(database, contract)
    yield database
    client.drop_database(name)


@pytest.fixture
def studio(database, contract, settings) -> StudioService:
    return StudioService(database, contract, real_server=settings.has_real_mongo)


@pytest.fixture
def client(settings, database):
    from fastapi.testclient import TestClient

    from stillwater_api.app import create_app

    app = create_app(settings=settings, database=database, seed_data=False)
    with TestClient(app) as test_client:
        yield test_client


requires_mongo = pytest.mark.skipif(
    not os.environ.get("MONGO_URL"), reason="needs a real MongoDB server (set MONGO_URL)"
)

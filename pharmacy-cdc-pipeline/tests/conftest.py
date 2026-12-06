from __future__ import annotations

from datetime import datetime

import pytest

from pharmacy_cdc_pipeline.source import SourceDatabase
from pharmacy_cdc_pipeline.warehouse import Warehouse
from pharmacy_cdc_pipeline.workload import Workload

T0 = datetime(2026, 10, 5, 9, 0)


@pytest.fixture
def source() -> SourceDatabase:
    db = SourceDatabase()
    yield db
    db.close()


@pytest.fixture
def warehouse() -> Warehouse:
    wh = Warehouse()
    yield wh
    wh.close()


@pytest.fixture
def trading(source: SourceDatabase) -> Workload:
    """A source with reference data and some history, its log purged."""
    workload = Workload(source, seed=5)
    workload.seed_reference_data(patients=300)
    workload.run(600)
    source.purge_log(source.max_lsn() + 1)
    return workload

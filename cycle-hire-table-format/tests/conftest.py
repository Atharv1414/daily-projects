from __future__ import annotations

import itertools
from datetime import date

import pyarrow as pa
import pytest

from cycle_hire_table.datagen import generate_trips
from cycle_hire_table.table import Table


@pytest.fixture(scope="session")
def trips() -> pa.Table:
    """Three days of trips (Mon-Wed) in the initial table schema."""
    return generate_trips(date(2026, 11, 2), 3, seed=7, weekday_trips=240).drop_columns(["bike_type"])


@pytest.fixture
def clock():
    """A deterministic millisecond clock that advances 1 second per call."""
    counter = itertools.count(1_700_000_000_000, 1000)
    return lambda: next(counter)


@pytest.fixture
def table(tmp_path, clock) -> Table:
    return Table.create(tmp_path / "trips", clock=clock, target_file_rows=100)

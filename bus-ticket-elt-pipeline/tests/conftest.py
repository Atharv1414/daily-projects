from pathlib import Path

import pytest

from bus_ticket_elt.data_generator import generate
from bus_ticket_elt.pipeline import connect, run


@pytest.fixture(scope="session")
def landing(tmp_path_factory) -> Path:
    return generate(tmp_path_factory.mktemp("lake"), seed=7)


@pytest.fixture(scope="session")
def loaded(landing, tmp_path_factory):
    db = tmp_path_factory.mktemp("wh") / "w.duckdb"
    summary = run(landing, db)
    return summary, db


@pytest.fixture()
def con(loaded):
    c = connect(loaded[1])
    yield c
    c.close()

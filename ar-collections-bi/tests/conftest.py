"""Shared fixtures: one in-memory warehouse built from the default seed."""

from __future__ import annotations

import duckdb
import pytest

from ar_collections_bi.data_generator import Ledger, generate
from ar_collections_bi.warehouse import create_model


@pytest.fixture(scope="session")
def ledger() -> Ledger:
    return generate(seed=42)


@pytest.fixture(scope="session")
def con(ledger: Ledger) -> duckdb.DuckDBPyConnection:
    connection = duckdb.connect()
    create_model(connection, ledger)
    yield connection
    connection.close()


@pytest.fixture()
def tiny_con() -> duckdb.DuckDBPyConnection:
    """A small, separate warehouse that tests may corrupt."""
    connection = duckdb.connect()
    create_model(connection, generate(seed=7, n_customers=40))
    yield connection
    connection.close()

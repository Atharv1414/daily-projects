"""Shared fixtures: one warehouse built once per test session."""

import pytest

from dealer_group_performance_bi.data_generator import generate
from dealer_group_performance_bi.warehouse import build_warehouse


@pytest.fixture(scope="session")
def data():
    return generate(seed=42)


@pytest.fixture(scope="session")
def con(data):
    connection = build_warehouse(data)
    yield connection
    connection.close()

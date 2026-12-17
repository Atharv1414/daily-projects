"""Shared fixtures: a small, fast warehouse built from a short seeded date range."""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from restaurant_menu_engineering_bi import data_generator, warehouse


@pytest.fixture(scope="session")
def raw_dir(tmp_path_factory):
    out = tmp_path_factory.mktemp("raw")
    # Spans the 6 April price review and two complete quarters (Q1 and Q2 2026).
    data_generator.generate(out, seed=7, start=date(2026, 1, 1), end=date(2026, 6, 30), scale=0.25)
    return out


@pytest.fixture(scope="session")
def con(raw_dir):
    connection = warehouse.connect()
    warehouse.build(connection, raw_dir)
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def raw_lines(raw_dir) -> pd.DataFrame:
    return pd.read_csv(raw_dir / "check_lines.csv")

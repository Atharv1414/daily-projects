"""Builds the DuckDB warehouse: raw extracts in, documented SQL layers run in order."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

import duckdb
import pandas as pd

from .generator import Generated, generate

log = logging.getLogger(__name__)

SQL_FILES = (
    "01_staging.sql",
    "02_dimensions.sql",
    "03_dim_employee.sql",
    "04_facts.sql",
    "05_marts.sql",
)


@dataclass
class BuildReport:
    seconds_by_step: dict[str, float] = field(default_factory=dict)
    row_counts: dict[str, int] = field(default_factory=dict)


def sql_text(name: str) -> str:
    return resources.files("workforce_pay_gap_bi").joinpath("sql", name).read_text()


def load_raw(con: duckdb.DuckDBPyConnection, data: Generated) -> None:
    for name, frame in data.tables().items():
        con.register(f"_frame_{name}", frame)
        con.execute(f"CREATE OR REPLACE TABLE raw_{name} AS SELECT * FROM _frame_{name}")
        con.unregister(f"_frame_{name}")


def build(
    data: Generated | None = None,
    path: str | Path = ":memory:",
    seed: int = 7,
    scale: float = 1.0,
) -> tuple[duckdb.DuckDBPyConnection, BuildReport]:
    """Generates (unless given) and loads raw data, then runs every SQL layer."""
    report = BuildReport()
    start = time.perf_counter()
    data = data if data is not None else generate(seed=seed, scale=scale)
    report.seconds_by_step["generate"] = round(time.perf_counter() - start, 2)
    con = duckdb.connect(str(path))
    start = time.perf_counter()
    load_raw(con, data)
    report.seconds_by_step["load raw"] = round(time.perf_counter() - start, 2)
    for name in SQL_FILES:
        start = time.perf_counter()
        con.execute(sql_text(name))
        report.seconds_by_step[name] = round(time.perf_counter() - start, 3)
    for (table,) in con.execute(
        "SELECT table_name FROM information_schema.tables ORDER BY table_name"
    ).fetchall():
        report.row_counts[table] = con.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
    log.info("warehouse built", extra={"tables": len(report.row_counts)})
    return con, report


def frame(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None) -> pd.DataFrame:
    return con.execute(sql, params or []).df()

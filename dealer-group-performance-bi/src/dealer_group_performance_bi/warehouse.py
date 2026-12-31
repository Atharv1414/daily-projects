"""Build the DuckDB star schema and its reporting views from generated data."""

from __future__ import annotations

from pathlib import Path

import duckdb

from dealer_group_performance_bi.data_generator import DealerData, generate

SQL_DIR = Path(__file__).resolve().parent / "sql"
LOAD_ORDER = [
    "dim_site",
    "dim_technician",
    "fact_vehicle_stock",
    "fact_workshop_job",
    "fact_tech_attendance",
    "fact_unit_target",
]


def _read_sql(name: str, sql_dir: Path = SQL_DIR) -> str:
    return (sql_dir / name).read_text(encoding="utf-8")


def build_warehouse(
    data: DealerData | None = None, path: str | Path = ":memory:", sql_dir: Path = SQL_DIR
) -> duckdb.DuckDBPyConnection:
    """Create (or rebuild) the schema, load every table and create the views. Returns an open connection."""
    data = data if data is not None else generate()
    con = duckdb.connect(str(path))
    con.execute(_read_sql("schema.sql", sql_dir))
    tables = data.tables()
    for name in LOAD_ORDER:
        frame = tables[name]  # noqa: F841 - referenced by name in the SQL below
        columns = ", ".join(frame.columns)
        con.execute(f"INSERT INTO {name} ({columns}) SELECT {columns} FROM frame")
    con.execute(_read_sql("views.sql", sql_dir))
    return con


def row_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Row count of every base table, for logging and tests."""
    names = ["dim_date", *LOAD_ORDER]
    return {n: con.execute(f"SELECT count(*) FROM {n}").fetchone()[0] for n in names}

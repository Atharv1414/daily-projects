"""Build the DuckDB warehouse: create the star schema, load the extracts, create the KPI views."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from pharma_sales_bi.data_generator import SyntheticData, generate

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"

# Load order respects the foreign keys.
TABLES: tuple[tuple[str, str], ...] = (
    ("dim_month", "months"),
    ("dim_region", "regions"),
    ("dim_account", "accounts"),
    ("dim_product", "products"),
    ("fact_sales", "sales"),
    ("fact_market_units", "market_units"),
    ("fact_patients", "patients"),
    ("fact_field_calls", "calls"),
    ("fact_region_target", "targets"),
)


def view_files(sql_dir: Path = SQL_DIR) -> list[Path]:
    """View definitions in dependency order (files are numbered)."""
    return sorted((sql_dir / "views").glob("*.sql"))


def build_warehouse(
    data: SyntheticData | None = None, path: str | Path = ":memory:", sql_dir: Path = SQL_DIR
) -> duckdb.DuckDBPyConnection:
    """Create the schema, load every table and create the views. Returns an open connection."""
    data = data if data is not None else generate()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).unlink(missing_ok=True)
    con = duckdb.connect(str(path))
    con.execute((sql_dir / "schema.sql").read_text(encoding="utf-8"))
    for table, attr in TABLES:
        frame: pd.DataFrame = getattr(data, attr)
        con.register("src", frame)
        cols = ", ".join(frame.columns)
        con.execute(f"INSERT INTO {table} ({cols}) SELECT {cols} FROM src")
        con.unregister("src")
    for view in view_files(sql_dir):
        con.execute(view.read_text(encoding="utf-8"))
    return con


def query(con: duckdb.DuckDBPyConnection, sql: str) -> pd.DataFrame:
    """Run SQL and return a DataFrame."""
    return con.execute(sql).df()


def row_counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Row count of every warehouse table."""
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t, _ in TABLES}

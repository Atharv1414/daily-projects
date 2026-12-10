"""Build the DuckDB accounts receivable warehouse: schema, ordered load, marts and views."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from .data_generator import Ledger, generate

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"
DEFAULT_DB = PROJECT_ROOT / "warehouse" / "ar.duckdb"

#: Load order follows the foreign keys in sql/schema.sql.
LOAD_ORDER = [
    "etl_batch",
    "dim_date",
    "dim_ageing_bucket",
    "dim_collector",
    "dim_customer",
    "fact_invoice",
    "fact_payment",
]


@dataclass(frozen=True)
class BuildResult:
    """Summary of a warehouse build."""

    db_path: Path
    row_counts: dict[str, int]


def sql_files(folder: str) -> list[Path]:
    """Return the ``.sql`` files in ``sql/<folder>`` in the order they must run."""
    return sorted((SQL_DIR / folder).glob("*.sql"))


def create_model(con: duckdb.DuckDBPyConnection, ledger: Ledger) -> dict[str, int]:
    """Create the schema, load the ledger and build marts and views on an open connection.

    Returns:
        Row counts for every loaded table and mart.
    """
    con.execute((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
    for table in LOAD_ORDER:
        frame = ledger[table]  # noqa: F841 - referenced by name in the SQL below
        con.execute(f"INSERT INTO {table} BY NAME SELECT * FROM frame")
    for path in sql_files("marts") + sql_files("views"):
        con.execute(path.read_text(encoding="utf-8"))
    tables = LOAD_ORDER + ["fact_ar_snapshot", "fact_ar_customer_month"]
    return {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchall()[0][0] for t in tables}


def build(db_path: Path = DEFAULT_DB, seed: int = 42, n_customers: int = 420) -> BuildResult:
    """Generate the ledger and (re)build the warehouse file at ``db_path``."""
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    for stale in (db_path, db_path.with_suffix(db_path.suffix + ".wal")):
        stale.unlink(missing_ok=True)
    ledger = generate(seed=seed, n_customers=n_customers)
    with duckdb.connect(str(db_path)) as con:
        counts = create_model(con, ledger)
    return BuildResult(db_path=db_path, row_counts=counts)


def connect(db_path: Path = DEFAULT_DB, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    """Open the warehouse; raises ``FileNotFoundError`` with a hint if it was never built."""
    db_path = Path(db_path)
    if not db_path.exists():
        raise FileNotFoundError(f"{db_path} not found - run `ar-bi build` first")
    return duckdb.connect(str(db_path), read_only=read_only)

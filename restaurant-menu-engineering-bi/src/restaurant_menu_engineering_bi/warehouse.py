"""Build the DuckDB warehouse from the raw exports by running the SQL files in order."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"
SQL_FILES = ("01_staging.sql", "02_dimensions.sql", "03_facts.sql", "04_marts.sql", "05_quality.sql")


class DataQualityError(RuntimeError):
    """Raised when an error-severity data-quality check fails."""


@dataclass(frozen=True)
class BuildSummary:
    tables: dict[str, int]
    dq: list[tuple[str, str, int]]


def connect(db_path: str | Path = ":memory:", read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Open the warehouse (``:memory:`` by default)."""
    return duckdb.connect(str(db_path), read_only=read_only)


def render_sql(name: str, raw_dir: str | Path) -> str:
    """Return a SQL file with ``{raw_dir}`` substituted (path normalised to forward slashes)."""
    text = (SQL_DIR / name).read_text(encoding="utf-8")
    return text.replace("{raw_dir}", Path(raw_dir).resolve().as_posix())


def build(con: duckdb.DuckDBPyConnection, raw_dir: str | Path) -> BuildSummary:
    """Run staging, dimensions, facts, marts and quality checks; raise on DQ errors."""
    for name in SQL_FILES:
        con.execute(render_sql(name, raw_dir))
    tables = {
        t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]  # noqa: S608 - fixed names
        for t in (
            "dim_date",
            "dim_site",
            "dim_menu_item",
            "dim_channel",
            "fact_sales_line",
            "fact_check",
            "fact_labour_day",
            "quarantine_check_lines",
        )
    }
    dq = [
        tuple(r) for r in con.execute("SELECT severity, check_name, failing_rows FROM dq_results").fetchall()
    ]
    failed = [name for sev, name, rows in dq if sev == "error" and rows]
    if failed:
        raise DataQualityError("data-quality checks failed: " + "; ".join(failed))
    return BuildSummary(tables=tables, dq=dq)  # type: ignore[arg-type]

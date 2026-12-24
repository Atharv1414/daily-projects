from pathlib import Path

import duckdb
import pytest

import pharma_sales_bi
from pharma_sales_bi.warehouse import SQL_DIR, build_warehouse, row_counts, view_files


def test_all_tables_loaded(con, data):
    counts = row_counts(con)
    assert counts["fact_sales"] == len(data.sales)
    assert counts["fact_market_units"] == 3 * len(data.sales)
    assert counts["dim_account"] == 60


def test_views_created(con):
    names = {r[0] for r in con.execute("SELECT view_name FROM duckdb_views() WHERE NOT internal").fetchall()}
    assert {"v_account_month", "v_kpi_region_ytd", "v_account_scorecard", "v_segment_summary"} <= names
    assert len(view_files()) == 6


def test_no_fan_out_in_account_month(con, data):
    total = con.execute("SELECT SUM(units), COUNT(*) FROM v_account_month").fetchone()
    assert total == (data.sales["units"].sum(), len(data.sales))


def test_constraints_reject_bad_rows(con):
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO dim_account VALUES (999, 'HA999', 'X', 1, 'Clinic')")


def test_file_database(tmp_path, data):
    db = tmp_path / "wh" / "pharma.duckdb"
    build_warehouse(data, db).close()
    assert duckdb.connect(str(db)).execute("SELECT COUNT(*) FROM dim_region").fetchone()[0] == 10


def test_sql_ships_inside_the_package():
    assert SQL_DIR.parent == Path(pharma_sales_bi.__file__).resolve().parent
    assert (SQL_DIR / "schema.sql").exists()

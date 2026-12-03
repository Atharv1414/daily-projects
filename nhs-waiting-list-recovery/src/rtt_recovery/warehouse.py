"""DuckDB warehouse: the reduced tables plus the SQL views in sql/, loaded into an in-memory database.

The agent's `run_sql` tool and the SQL analyses both run here. The connection is opened with external access
switched off, so SQL cannot read or write files, and the tables are copied in from pandas first.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import duckdb
import pandas as pd

from rtt_recovery import analysis as A
from rtt_recovery import data as D

SQL = D.ROOT / "sql"

TABLES = {
    "provider_month": "One row per month x provider x specialty: waiting (list size), under_18, over_52, over_65, "
    "new_periods (referrals joining), stops_admitted, stops_non_admitted (treatments). specialty 'C_999' is all "
    "specialties.",
    "providers": "provider (code), name, icb_code, icb (integrated care board), type ('NHS trust' or "
    "'Independent sector').",
    "specialties": "specialty (code), name.",
    "national_bins": "England's list by month x specialty x week waited (0..104, 104 = over 104 weeks).",
    "targets": "Per provider: March 2026 baseline, March 2027 target, latest performance, gap in pathways and "
    "status (Met / On track / Behind / Going backwards). Only providers with 1,000+ pathways.",
}
VIEWS = ["national", "specialty_latest", "icb_latest", "trust_gap_pareto", "spotlight_trend"]


def view_sql(name: str) -> str:
    return (SQL / f"{name}.sql").read_text()


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    for name, df in _frames().items():
        con.register(f"_{name}", df)
        con.execute(f"CREATE TABLE {name} AS SELECT * FROM _{name}")
        con.unregister(f"_{name}")
    for v in VIEWS:
        con.execute(f"CREATE VIEW {v} AS {view_sql(v)}")
    con.execute("SET enable_external_access = false")
    con.execute("SET lock_configuration = true")
    return con


@cache
def _frames() -> dict[str, pd.DataFrame]:
    t = A.trust_targets().reset_index()
    targets = t[
        [
            "provider",
            "name",
            "icb",
            "type",
            "waiting",
            "pct_18_baseline",
            "pct_18",
            "target",
            "gap_pp",
            "gap_pathways",
            "status",
            "change_since_baseline",
        ]
    ]
    return {
        "provider_month": D.provider_month(),
        "providers": D.providers(),
        "specialties": pd.DataFrame(sorted(D.specialties().items()), columns=["specialty", "name"]),
        "national_bins": D.national_bins(),
        "targets": targets,
    }


@cache
def shared() -> duckdb.DuckDBPyConnection:
    return connect()


def query(sql: str, con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    return (con or shared()).execute(sql).df()


def describe() -> dict:
    con = shared()
    out = {}
    for name, about in TABLES.items():
        cols = con.execute(f"DESCRIBE {name}").df()[["column_name", "column_type"]].values.tolist()
        out[name] = {"about": about, "columns": cols}
    for v in VIEWS:
        cols = con.execute(f"DESCRIBE {v}").df()[["column_name", "column_type"]].values.tolist()
        out[v] = {"about": view_sql(v).splitlines()[0].lstrip("- "), "columns": cols}
    return out


def write_sql_outputs(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for v in VIEWS:
        query(f"SELECT * FROM {v}").to_csv(out / f"{v}.csv", index=False)

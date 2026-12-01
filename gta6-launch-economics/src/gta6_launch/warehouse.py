"""A small DuckDB warehouse over the downloaded data, and the SQL versions of the analyses.

The CSVs are reshaped into long, tidy tables:

* ``en_articles(date, article, views)``: English Wikipedia daily views
* ``gta6_languages(date, lang, views)``: the GTA VI article in ten languages
* ``launch_benchmarks(game, launch, date, day, views)``: seven big launches
* ``prices(date, symbol, close)``: daily adjusted closes

The queries live in ``sql/`` and are tested against the pandas implementations, so the two always agree.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

from gta6_launch.attention import DATA

SQL = Path(__file__).resolve().parents[2] / "sql"
QUERIES = ("attention_spikes", "launch_benchmarks", "language_spread", "event_study")


def connect(data: Path = DATA) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(":memory:")
    wide = {
        "en_articles": ("wiki_en_articles.csv", "article"),
        "gta6_languages": ("wiki_gta6_languages.csv", "lang"),
        "prices": ("prices.csv", "symbol"),
    }
    for table, (file, key) in wide.items():
        value = "close" if table == "prices" else "views"
        path = str(data / file).replace("'", "''")
        con.execute(
            f"""
            CREATE TABLE {table} AS
            UNPIVOT (SELECT * FROM read_csv('{path}', header = true, dateformat = '%Y-%m-%d'))
            ON COLUMNS(* EXCLUDE (date)) INTO NAME {key} VALUE {value}
            """
        )
    path = str(data / "wiki_launch_benchmarks.csv").replace("'", "''")
    con.execute(f"CREATE TABLE launch_benchmarks AS SELECT * FROM read_csv('{path}', header = true)")
    return con


def query(name: str, con: duckdb.DuckDBPyConnection | None = None) -> pd.DataFrame:
    if name not in QUERIES:
        raise ValueError(f"unknown query {name!r}; choose from {QUERIES}")
    con = connect() if con is None else con
    return con.execute((SQL / f"{name}.sql").read_text(encoding="utf-8")).df()


def run_all() -> dict[str, pd.DataFrame]:
    con = connect()
    return {name: query(name, con) for name in QUERIES}

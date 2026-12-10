"""Loads the extracts into DuckDB and runs the numbered SQL files in order."""

from __future__ import annotations

import logging
import time
from importlib import resources
from pathlib import Path

import duckdb

from .generator import Extracts

log = logging.getLogger(__name__)


class BuildError(RuntimeError):
    """A SQL step failed. The message names the file."""


def sql_steps() -> list[tuple[str, str]]:
    folder = resources.files(__package__) / "sql"
    files = sorted((f for f in folder.iterdir() if f.name.endswith(".sql")), key=lambda f: f.name)
    return [(f.name, f.read_text()) for f in files]


def build(extracts: Extracts, path: Path | str = ":memory:") -> duckdb.DuckDBPyConnection:
    """Builds the warehouse. Every step is `create or replace`, so a rebuild is always safe."""
    con = duckdb.connect(str(path))
    for name, frame in extracts.tables().items():
        con.register("incoming", frame)
        con.execute(f"create or replace table raw_{name} as select * from incoming")
        con.unregister("incoming")
    con.execute("create or replace table build_log (step text, seconds double)")
    for name, sql in sql_steps():
        started = time.perf_counter()
        try:
            con.execute(sql)
        except duckdb.Error as error:
            raise BuildError(f"{name}: {error}") from error
        seconds = time.perf_counter() - started
        con.execute("insert into build_log values (?, ?)", [name, seconds])
        log.info("built", extra={"step": name, "seconds": round(seconds, 3)})
    return con

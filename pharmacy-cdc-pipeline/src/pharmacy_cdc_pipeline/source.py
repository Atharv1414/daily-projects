"""The source system: a SQLite dispensing database with trigger-based change capture.

Every write runs inside :meth:`SourceDatabase.transaction`, which registers a transaction id
and a commit timestamp, and ends with a COMMIT marker in the log. Triggers on each table copy
row images into ``_cdc_log`` in the same SQLite transaction, so a rolled-back transaction leaves
no trace in the log and a committed one is always complete. This is the same contract a
database's write-ahead log gives a tool such as Debezium.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from .model import TABLES, TableSpec

_INFRA = """
CREATE TABLE IF NOT EXISTS _cdc_tx (
    txid INTEGER PRIMARY KEY AUTOINCREMENT,
    commit_ts TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS _cdc_ctx (one INTEGER PRIMARY KEY CHECK (one = 1), txid INTEGER);
INSERT OR IGNORE INTO _cdc_ctx (one, txid) VALUES (1, NULL);
CREATE TABLE IF NOT EXISTS _cdc_log (
    lsn INTEGER PRIMARY KEY AUTOINCREMENT,
    txid INTEGER NOT NULL,
    tbl TEXT NOT NULL,
    op TEXT NOT NULL CHECK (op IN ('I', 'U', 'D', 'C', 'S', 'W')),
    pk TEXT,
    before TEXT,
    after TEXT
);
"""


class SourceDatabase:
    """The pharmacy chain's operational database."""

    def __init__(self, path: str = ":memory:") -> None:
        self.conn = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(_INFRA)
        for spec in TABLES.values():
            cols = ", ".join(f"{c} {t}" for c, t in spec.columns.items())
            self.conn.execute(
                f"CREATE TABLE IF NOT EXISTS {spec.name} "
                f"({cols}, PRIMARY KEY ({', '.join(spec.key)}))"
            )
            self._install_triggers(spec.name)

    # -- change capture ---------------------------------------------------------------------

    def columns(self, table: str) -> dict[str, str]:
        rows = self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        return {r["name"]: r["type"] or "TEXT" for r in rows}

    def _install_triggers(self, table: str) -> None:
        cols = list(self.columns(table))
        key = TABLES[table].key

        def image(ref: str) -> str:
            return "json_object(" + ", ".join(f"'{c}', {ref}.{c}" for c in cols) + ")"

        def pk(ref: str) -> str:
            return "json_array(" + ", ".join(f"{ref}.{c}" for c in key) + ")"

        ctx = "(SELECT txid FROM _cdc_ctx)"
        statements = {
            "ins": ("INSERT", "I", pk("NEW"), "NULL", image("NEW")),
            "upd": ("UPDATE", "U", pk("NEW"), image("OLD"), image("NEW")),
            "del": ("DELETE", "D", pk("OLD"), image("OLD"), "NULL"),
        }
        for suffix, (event, op, pk_expr, before, after) in statements.items():
            self.conn.execute(f"DROP TRIGGER IF EXISTS cdc_{table}_{suffix}")
            self.conn.execute(
                f"CREATE TRIGGER cdc_{table}_{suffix} AFTER {event} ON {table} BEGIN "
                f"INSERT INTO _cdc_log (txid, tbl, op, pk, before, after) "
                f"VALUES ({ctx}, '{table}', '{op}', {pk_expr}, {before}, {after}); END"
            )

    @contextmanager
    def transaction(self, commit_ts: datetime) -> Iterator[sqlite3.Connection]:
        """A source transaction. Its changes and its COMMIT marker share one SQLite transaction."""
        conn = self.conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            txid = conn.execute(
                "INSERT INTO _cdc_tx (commit_ts) VALUES (?) RETURNING txid",
                (commit_ts.isoformat(),),
            ).fetchone()[0]
            conn.execute("UPDATE _cdc_ctx SET txid = ?", (txid,))
            yield conn
            conn.execute("INSERT INTO _cdc_log (txid, tbl, op) VALUES (?, '', 'C')", (txid,))
            conn.execute("UPDATE _cdc_ctx SET txid = NULL")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise

    def add_column(self, table: str, column: str, sql_type: str, commit_ts: datetime) -> None:
        """Online schema change: add a nullable column and announce it in the log."""
        with self.transaction(commit_ts) as conn:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}")
            self._install_triggers(table)
            self._log_schema(conn, table, self.columns(table))

    def announce_schema(self, table: str, columns: dict[str, str], commit_ts: datetime) -> None:
        """Writes a schema event without changing the table (used to simulate upstream DDL)."""
        with self.transaction(commit_ts) as conn:
            self._log_schema(conn, table, columns)

    @staticmethod
    def _log_schema(conn: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
        conn.execute(
            "INSERT INTO _cdc_log (txid, tbl, op, after) "
            "VALUES ((SELECT txid FROM _cdc_ctx), ?, 'S', ?)",
            (table, json.dumps({"columns": columns})),
        )

    def write_watermark(self, kind: str, chunk_id: str, commit_ts: datetime) -> int:
        """Writes a snapshot watermark into the log and returns its LSN."""
        with self.transaction(commit_ts) as conn:
            return conn.execute(
                "INSERT INTO _cdc_log (txid, tbl, op, after) "
                "VALUES ((SELECT txid FROM _cdc_ctx), '', 'W', ?) RETURNING lsn",
                (json.dumps({"kind": kind, "chunk": chunk_id}),),
            ).fetchone()[0]

    # -- reading ----------------------------------------------------------------------------

    def read_log(self, after_lsn: int, limit: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT l.lsn, l.txid, l.tbl, l.op, l.pk, l.before, l.after, t.commit_ts "
            "FROM _cdc_log AS l JOIN _cdc_tx AS t ON t.txid = l.txid "
            "WHERE l.lsn > ? ORDER BY l.lsn LIMIT ?",
            (after_lsn, limit),
        ).fetchall()

    def max_lsn(self) -> int:
        return self.conn.execute("SELECT coalesce(max(lsn), 0) FROM _cdc_log").fetchone()[0]

    def min_lsn(self) -> int:
        return self.conn.execute("SELECT coalesce(min(lsn), 0) FROM _cdc_log").fetchone()[0]

    def purge_log(self, before_lsn: int) -> int:
        """Log retention: drops entries older than ``before_lsn``."""
        return self.conn.execute("DELETE FROM _cdc_log WHERE lsn < ?", (before_lsn,)).rowcount

    def max_key(self, spec: TableSpec) -> tuple[Any, ...] | None:
        key = ", ".join(spec.key)
        row = self.conn.execute(
            f"SELECT {key} FROM {spec.name} ORDER BY "
            + ", ".join(f"{c} DESC" for c in spec.key)
            + " LIMIT 1"
        ).fetchone()
        return tuple(row) if row else None

    def select_chunk(
        self,
        spec: TableSpec,
        after_key: tuple[Any, ...] | None,
        limit: int,
        up_to: tuple[Any, ...] | None = None,
    ) -> list[dict[str, Any]]:
        """Rows in key order after ``after_key`` (and up to ``up_to``): one snapshot chunk."""
        key = ", ".join(spec.key)
        marks = ", ".join("?" for _ in spec.key)
        conditions: list[str] = []
        params: list[Any] = []
        if after_key is not None:
            conditions.append(f"({key}) > ({marks})")
            params.extend(after_key)
        if up_to is not None:
            conditions.append(f"({key}) <= ({marks})")
            params.extend(up_to)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = self.conn.execute(
            f"SELECT * FROM {spec.name} {where} ORDER BY {key} LIMIT ?", (*params, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def fetch_all(self, table: str) -> list[dict[str, Any]]:
        return [dict(r) for r in self.conn.execute(f"SELECT * FROM {table}").fetchall()]

    def count(self, table: str) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def close(self) -> None:
        self.conn.close()

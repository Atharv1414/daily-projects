"""SQLite: the event log, the views that people read, and the engine's place in the log."""

from __future__ import annotations

import json
import sqlite3
import zlib
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from live_marketplace_views.errors import StateError
from live_marketplace_views.plan import Plan
from live_marketplace_views.zset import Row, ZSet

SCHEMA_VERSION = 1
SCHEMA = """
CREATE TABLE events (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    body TEXT NOT NULL
) STRICT;
CREATE TABLE rejected (
    position INTEGER PRIMARY KEY REFERENCES events (position),
    reason TEXT NOT NULL
) STRICT;
-- One row: how far the views are, and which definitions they were built with.
CREATE TABLE progress (
    only INTEGER PRIMARY KEY CHECK (only = 1),
    position INTEGER NOT NULL,
    batch INTEGER NOT NULL,
    fingerprint TEXT NOT NULL
) STRICT;
CREATE TABLE snapshot (
    only INTEGER PRIMARY KEY CHECK (only = 1),
    position INTEGER NOT NULL,
    fingerprint TEXT NOT NULL,
    body BLOB NOT NULL
) STRICT;
-- What changed in each view, for screens that would rather be told than ask again.
CREATE TABLE view_changes (
    batch INTEGER NOT NULL,
    view TEXT NOT NULL,
    line TEXT NOT NULL,
    weight INTEGER NOT NULL,
    PRIMARY KEY (batch, view, line)
) STRICT, WITHOUT ROWID;
"""


@dataclass(frozen=True)
class Progress:
    position: int
    batch: int
    fingerprint: str


@dataclass(frozen=True)
class StoredEvent:
    position: int
    body: Any


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, isolation_level=None, timeout=15)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = NORMAL")
        self._db.execute("PRAGMA foreign_keys = ON")
        with self.transaction():
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for statement in SCHEMA.split(";\n"):
                    self._db.execute(statement)
                self._db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise StateError(f"database version {version}, this program needs {SCHEMA_VERSION}")

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    # The log

    def append(self, events: Iterable[Mapping[str, Any]]) -> tuple[int, int]:
        """Adds events to the log. Returns how many were new and how many had been sent before."""
        new = repeated = 0
        with self.transaction():
            for event in events:
                event_id = event.get("event_id")
                if not isinstance(event_id, str) or not event_id:
                    raise ValueError("every event needs an event_id")
                body = json.dumps({k: v for k, v in event.items() if k != "event_id"})
                added = self._db.execute(
                    "INSERT INTO events (event_id, body) VALUES (?, ?) ON CONFLICT DO NOTHING",
                    (event_id, body),
                ).rowcount
                new += added
                repeated += 1 - added
        return new, repeated

    def events(self, after: int, limit: int = -1, until: int | None = None) -> list[StoredEvent]:
        rows = self._db.execute(
            "SELECT position, body FROM events WHERE position > ? AND position <= ? "
            "ORDER BY position LIMIT ?",
            (after, until if until is not None else 2**62, limit),
        )
        return [StoredEvent(position, json.loads(body)) for position, body in rows]

    def reject(self, position: int, reason: str) -> None:
        self._db.execute("INSERT INTO rejected VALUES (?, ?)", (position, reason))

    def rejected(self) -> list[tuple[int, str]]:
        return self._db.execute("SELECT * FROM rejected ORDER BY position").fetchall()

    # Progress and state

    def progress(self) -> Progress | None:
        row = self._db.execute("SELECT position, batch, fingerprint FROM progress").fetchone()
        return Progress(*row) if row else None

    def set_progress(self, progress: Progress) -> None:
        self._db.execute(
            "INSERT OR REPLACE INTO progress VALUES (1, ?, ?, ?)",
            (progress.position, progress.batch, progress.fingerprint),
        )

    def save_snapshot(self, position: int, fingerprint: str, state: Any) -> int:
        body = zlib.compress(json.dumps(state, separators=(",", ":")).encode(), 1)
        self._db.execute(
            "INSERT OR REPLACE INTO snapshot VALUES (1, ?, ?, ?)", (position, fingerprint, body)
        )
        return len(body)

    def snapshot(self, fingerprint: str) -> tuple[int, Any] | None:
        """The stored state, if it was made by these same views."""
        row = self._db.execute(
            "SELECT position, body FROM snapshot WHERE fingerprint = ?", (fingerprint,)
        ).fetchone()
        return (row[0], json.loads(zlib.decompress(row[1]))) if row else None

    # Views

    def create_views(self, views: Mapping[str, Plan]) -> None:
        """Drops whatever views there are and creates empty ones."""
        stale = self._db.execute(
            "SELECT name FROM sqlite_schema WHERE type = 'table' AND name LIKE 'view\\_\\_%' "
            "ESCAPE '\\'"
        ).fetchall()
        for (name,) in stale:
            self._db.execute(f'DROP TABLE "{name}"')
        self._db.execute("DELETE FROM view_changes")
        for name, plan in views.items():
            columns = ", ".join(f'"{column}"' for column in plan.columns)
            self._db.execute(
                f'CREATE TABLE "view__{name}" (line_ TEXT PRIMARY KEY, '
                f"copies_ INTEGER NOT NULL CHECK (copies_ >= 0), {columns}) WITHOUT ROWID"
            )

    def change_view(self, name: str, delta: ZSet, batch: int, keep_batches: int) -> None:
        table = f'"view__{name}"'
        for row, weight in delta.items():
            line = _line(row)
            if weight > 0:
                marks = ", ".join("?" * (len(row) + 2))
                self._db.execute(
                    f"INSERT INTO {table} VALUES ({marks}) "
                    "ON CONFLICT DO UPDATE SET copies_ = copies_ + excluded.copies_",
                    (line, weight, *row),
                )
            else:
                found = self._db.execute(
                    f"UPDATE {table} SET copies_ = copies_ + ? WHERE line_ = ? AND copies_ >= ?",
                    (weight, line, -weight),
                ).rowcount
                if found != 1:
                    raise StateError(f"{name} should contain {line}, but does not")
                self._db.execute(f"DELETE FROM {table} WHERE line_ = ? AND copies_ = 0", (line,))
            self._db.execute(
                "INSERT INTO view_changes VALUES (?, ?, ?, ?)", (batch, name, line, weight)
            )
        self._db.execute(
            "DELETE FROM view_changes WHERE view = ? AND batch <= ?", (name, batch - keep_batches)
        )

    def read_view(self, name: str, columns: Sequence[str]) -> ZSet:
        names = ", ".join(f'"{column}"' for column in columns)
        rows = self._db.execute(f'SELECT copies_, {names} FROM "view__{name}"')
        return ZSet((tuple(row[1:]), row[0]) for row in rows)

    def changes(self, view: str, after_batch: int) -> list[tuple[int, Row, int]]:
        rows = self._db.execute(
            "SELECT batch, line, weight FROM view_changes WHERE view = ? AND batch > ? "
            "ORDER BY batch, weight, line",
            (view, after_batch),
        )
        return [(batch, tuple(json.loads(line)), weight) for batch, line, weight in rows]


def _line(row: Row) -> str:
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"))

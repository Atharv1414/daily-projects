"""The run's memory: an append-only list of what happened, in SQLite.

Only the worker holding the lease may write, and every lease has a number (its epoch). A worker that
was paused, lost its lease and then woke up still thinks it is in charge. Its writes carry the old
epoch and are refused.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from typing import Any

from .errors import LostLease

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id      TEXT PRIMARY KEY,
    case_json   TEXT NOT NULL,
    status      TEXT NOT NULL
                CHECK (status IN ('ready', 'sleeping', 'asking', 'finished', 'stopped')),
    wake_on     TEXT,
    epoch       INTEGER NOT NULL DEFAULT 0,
    lease_until REAL NOT NULL DEFAULT 0
) STRICT;
CREATE TABLE IF NOT EXISTS events (
    run_id  TEXT NOT NULL REFERENCES runs (run_id),
    seq     INTEGER NOT NULL,
    epoch   INTEGER NOT NULL,
    day     TEXT NOT NULL,
    kind    TEXT NOT NULL,
    body    TEXT NOT NULL,
    PRIMARY KEY (run_id, seq)
) STRICT, WITHOUT ROWID;
CREATE TRIGGER IF NOT EXISTS events_never_change BEFORE UPDATE ON events
BEGIN SELECT RAISE(ABORT, 'the journal is append-only'); END;
CREATE TRIGGER IF NOT EXISTS events_never_go BEFORE DELETE ON events
BEGIN SELECT RAISE(ABORT, 'the journal is append-only'); END;
"""


@dataclass(frozen=True)
class Event:
    seq: int
    day: str
    kind: str
    body: dict[str, Any]


class Journal:
    def __init__(self, path: str = ":memory:") -> None:
        self._db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = FULL")  # "recorded" has to mean on the disk
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    # --- runs and leases ----------------------------------------------------------------

    def create(self, run_id: str, case: dict[str, Any]) -> None:
        self._db.execute(
            "INSERT INTO runs (run_id, case_json, status) VALUES (?, ?, 'ready')",
            (run_id, json.dumps(case)),
        )

    def claim(self, run_id: str, now: float, seconds: float = 60) -> int | None:
        """Takes the run if nobody holds it. Returns the epoch to write with."""
        row = self._db.execute(
            "UPDATE runs SET epoch = epoch + 1, lease_until = ? "
            "WHERE run_id = ? AND lease_until <= ? RETURNING epoch",
            (now + seconds, run_id, now),
        ).fetchone()
        return row[0] if row else None

    def release(self, run_id: str, epoch: int) -> None:
        self._db.execute(
            "UPDATE runs SET lease_until = 0 WHERE run_id = ? AND epoch = ?", (run_id, epoch)
        )

    def status(self, run_id: str) -> tuple[str, date | None]:
        status, wake = self._db.execute(
            "SELECT status, wake_on FROM runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        return status, date.fromisoformat(wake) if wake else None

    def runs(self) -> list[str]:
        return [r[0] for r in self._db.execute("SELECT run_id FROM runs ORDER BY run_id")]

    # --- events -------------------------------------------------------------------------

    def append(
        self,
        run_id: str,
        epoch: int,
        day: date,
        kind: str,
        body: dict[str, Any],
        status: str | None = None,
        wake_on: date | None = None,
    ) -> int:
        """Writes one event and, in the same transaction, any change of the run's status."""
        with self._transaction():
            current = self._db.execute(
                "SELECT epoch FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if current is None or current[0] != epoch:
                raise LostLease(f"run {run_id} now belongs to another worker")
            seq = self._db.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM events WHERE run_id = ?", (run_id,)
            ).fetchone()[0]
            self._db.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?)",
                (run_id, seq, epoch, day.isoformat(), kind, json.dumps(body)),
            )
            if status is not None:
                self._db.execute(
                    "UPDATE runs SET status = ?, wake_on = ? WHERE run_id = ?",
                    (status, wake_on.isoformat() if wake_on else None, run_id),
                )
        return seq

    def events(self, run_id: str) -> list[Event]:
        rows = self._db.execute(
            "SELECT seq, day, kind, body FROM events WHERE run_id = ? ORDER BY seq", (run_id,)
        )
        return [Event(seq, day, kind, json.loads(body)) for seq, day, kind, body in rows]

    def facts(self, run_id: str) -> list[dict[str, Any]]:
        return [f for e in self.events(run_id) for f in e.body.get("facts", [])]

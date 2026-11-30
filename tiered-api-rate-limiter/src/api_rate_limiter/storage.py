"""State stores for rate-limit counters.

A store hands out *transactions*: inside one, the limiter reads every rule's state for a
client, decides, and writes back the new states, and no other caller can interleave. That
is what stops two concurrent requests from both seeing "1 remaining" and both getting in.

* :class:`MemoryStore` - one process, guarded by a lock. Fast; state is lost on restart.
* :class:`SQLiteStore` - shared by every worker process on one host. Uses
  ``BEGIN IMMEDIATE`` so the read-decide-write cycle holds SQLite's write lock.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .algorithms import State


class Transaction(ABC):
    """Read/write access to rate-limit state for the lifetime of one ``with`` block."""

    @abstractmethod
    def get(self, key: str) -> State | None: ...

    @abstractmethod
    def put(self, key: str, state: State, expires_at: float) -> None:
        """Store ``state``; it may be discarded after ``expires_at`` (epoch seconds)."""


class Store(ABC):
    """Somewhere to keep per-client limiter state."""

    @abstractmethod
    @contextmanager
    def transaction(self) -> Iterator[Transaction]: ...

    @abstractmethod
    def purge(self, now: float) -> int:
        """Delete expired entries; returns how many were removed."""

    @abstractmethod
    def __len__(self) -> int: ...


class _MemoryTransaction(Transaction):
    def __init__(self, data: dict[str, tuple[State, float]]) -> None:
        self._data = data

    def get(self, key: str) -> State | None:
        entry = self._data.get(key)
        return dict(entry[0]) if entry else None

    def put(self, key: str, state: State, expires_at: float) -> None:
        self._data[key] = (dict(state), expires_at)


class MemoryStore(Store):
    """In-process store. Thread-safe; not shared between processes."""

    def __init__(self) -> None:
        self._data: dict[str, tuple[State, float]] = {}
        self._lock = threading.Lock()

    @contextmanager
    def transaction(self) -> Iterator[Transaction]:
        with self._lock:
            yield _MemoryTransaction(self._data)

    def purge(self, now: float) -> int:
        with self._lock:
            expired = [k for k, (_, exp) in self._data.items() if exp <= now]
            for key in expired:
                del self._data[key]
            return len(expired)

    def __len__(self) -> int:
        return len(self._data)


_SCHEMA = """
CREATE TABLE IF NOT EXISTS limiter_state (
    key        TEXT PRIMARY KEY,
    state      TEXT NOT NULL,      -- JSON written by an algorithm
    expires_at REAL NOT NULL      -- safe to delete after this epoch time
);
CREATE INDEX IF NOT EXISTS ix_limiter_state_expires ON limiter_state (expires_at);
"""


class _SQLiteTransaction(Transaction):
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get(self, key: str) -> State | None:
        row = self._conn.execute("SELECT state FROM limiter_state WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, state: State, expires_at: float) -> None:
        self._conn.execute(
            "INSERT INTO limiter_state (key, state, expires_at) VALUES (?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET state = excluded.state, expires_at = excluded.expires_at",
            (key, json.dumps(state, separators=(",", ":")), expires_at),
        )


class SQLiteStore(Store):
    """Store backed by a SQLite file, safe across threads and worker processes.

    Each transaction opens its own connection and takes SQLite's write lock up front
    (``BEGIN IMMEDIATE``), so concurrent read-decide-write cycles run one at a time.
    """

    def __init__(self, path: str | Path, timeout: float = 10.0) -> None:
        self.path = str(path)
        self.timeout = timeout
        conn = self._connect()
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(_SCHEMA)
        finally:
            conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=self.timeout, isolation_level=None)
        conn.execute(f"PRAGMA busy_timeout = {int(self.timeout * 1000)}")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[Transaction]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield _SQLiteTransaction(conn)
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        finally:
            conn.close()

    def purge(self, now: float) -> int:
        conn = self._connect()
        try:
            with conn:
                return conn.execute("DELETE FROM limiter_state WHERE expires_at <= ?", (now,)).rowcount
        finally:
            conn.close()

    def __len__(self) -> int:
        conn = self._connect()
        try:
            return conn.execute("SELECT COUNT(*) FROM limiter_state").fetchone()[0]
        finally:
            conn.close()

"""SQLite persistence: learners, memories with embeddings, attempts, reviews, escalations, audit."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import numpy as np

from .domain import Attempt, Learner, MemoryItem, MemoryKind, ReviewState

SCHEMA_VERSION = 2

MIGRATIONS: dict[int, str] = {
    1: """
    CREATE TABLE learners (
        id TEXT PRIMARY KEY, display_name TEXT NOT NULL, year_group INTEGER NOT NULL,
        tier TEXT NOT NULL CHECK (tier IN ('Foundation', 'Higher')),
        parent_contact_on_file INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE memories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        learner_id TEXT NOT NULL REFERENCES learners (id),
        kind TEXT NOT NULL, text TEXT NOT NULL, slot TEXT, topic_id TEXT,
        importance REAL NOT NULL CHECK (importance BETWEEN 0 AND 1),
        created_at TEXT NOT NULL, last_used_at TEXT, use_count INTEGER NOT NULL DEFAULT 0,
        superseded_by INTEGER REFERENCES memories (id), session_id TEXT,
        embedding BLOB NOT NULL
    );
    CREATE INDEX ix_memories_learner ON memories (learner_id, superseded_by);
    CREATE UNIQUE INDEX ux_memories_active_slot
        ON memories (learner_id, slot) WHERE slot IS NOT NULL AND superseded_by IS NULL;
    CREATE TABLE attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT, learner_id TEXT NOT NULL REFERENCES learners (id),
        question_id TEXT NOT NULL, topic_id TEXT NOT NULL, correct INTEGER NOT NULL,
        answered_at TEXT NOT NULL, session_id TEXT NOT NULL
    );
    CREATE TABLE reviews (
        learner_id TEXT NOT NULL, topic_id TEXT NOT NULL, easiness REAL NOT NULL,
        interval_days INTEGER NOT NULL, repetitions INTEGER NOT NULL, due TEXT NOT NULL,
        PRIMARY KEY (learner_id, topic_id)
    );
    """,
    2: """
    -- Escalations hold no transcript text: the safeguarding lead reads the live conversation.
    CREATE TABLE escalations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, learner_id TEXT NOT NULL, raised_at TEXT NOT NULL,
        category TEXT NOT NULL, session_id TEXT
    );
    CREATE TABLE audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, learner_id TEXT,
        action TEXT NOT NULL, detail TEXT NOT NULL
    );
    """,
}


class Store:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.path = str(path)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.migrate()

    def migrate(self) -> int:
        current = self.conn.execute("PRAGMA user_version").fetchone()[0]
        applied = 0
        for version in sorted(MIGRATIONS):
            if version > current:
                with self.tx():
                    self.conn.executescript(MIGRATIONS[version])
                    self.conn.execute(f"PRAGMA user_version = {version}")
                applied += 1
        return applied

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise

    def close(self) -> None:
        self.conn.close()

    # learners -----------------------------------------------------------------------------
    def upsert_learner(self, learner: Learner) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO learners VALUES (?, ?, ?, ?, ?) ON CONFLICT (id) DO UPDATE SET "
                "display_name = excluded.display_name, year_group = excluded.year_group, "
                "tier = excluded.tier, parent_contact_on_file = excluded.parent_contact_on_file",
                (
                    learner.id,
                    learner.display_name,
                    learner.year_group,
                    learner.tier,
                    int(learner.parent_contact_on_file),
                ),
            )

    def learner(self, learner_id: str) -> Learner | None:
        row = self.conn.execute("SELECT * FROM learners WHERE id = ?", (learner_id,)).fetchone()
        if row is None:
            return None
        return Learner(
            id=row["id"],
            display_name=row["display_name"],
            year_group=row["year_group"],
            tier=row["tier"],
            parent_contact_on_file=bool(row["parent_contact_on_file"]),
        )

    # memories -----------------------------------------------------------------------------
    def insert_memory(
        self,
        learner_id: str,
        kind: MemoryKind,
        text: str,
        slot: str | None,
        topic_id: str | None,
        importance: float,
        created_at: datetime,
        session_id: str | None,
        embedding: np.ndarray,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO memories (learner_id, kind, text, slot, topic_id, importance, created_at, "
            "session_id, embedding) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                learner_id,
                kind.value,
                text,
                slot,
                topic_id,
                importance,
                created_at.isoformat(),
                session_id,
                embedding.astype(np.float32).tobytes(),
            ),
        )
        return int(cur.lastrowid)

    def memories(
        self, learner_id: str, include_superseded: bool = False
    ) -> list[tuple[MemoryItem, np.ndarray]]:
        sql = "SELECT * FROM memories WHERE learner_id = ?"
        if not include_superseded:
            sql += " AND superseded_by IS NULL"
        rows = self.conn.execute(sql + " ORDER BY id", (learner_id,)).fetchall()
        return [(_item(r), np.frombuffer(r["embedding"], dtype=np.float32)) for r in rows]

    def memory(self, memory_id: int) -> MemoryItem | None:
        row = self.conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
        return _item(row) if row else None

    def active_slot(self, learner_id: str, slot: str) -> MemoryItem | None:
        row = self.conn.execute(
            "SELECT * FROM memories WHERE learner_id = ? AND slot = ? AND superseded_by IS NULL",
            (learner_id, slot),
        ).fetchone()
        return _item(row) if row else None

    def touch(self, memory_ids: list[int], at: datetime) -> None:
        with self.tx() as c:
            c.executemany(
                "UPDATE memories SET last_used_at = ?, use_count = use_count + 1 WHERE id = ?",
                [(at.isoformat(), i) for i in memory_ids],
            )

    # attempts and reviews -----------------------------------------------------------------
    def add_attempt(self, attempt: Attempt) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO attempts (learner_id, question_id, topic_id, correct, answered_at, "
                "session_id) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    attempt.learner_id,
                    attempt.question_id,
                    attempt.topic_id,
                    int(attempt.correct),
                    attempt.answered_at.isoformat(),
                    attempt.session_id,
                ),
            )

    def attempts(self, learner_id: str, session_id: str | None = None) -> list[Attempt]:
        sql, args = "SELECT * FROM attempts WHERE learner_id = ?", [learner_id]
        if session_id:
            sql += " AND session_id = ?"
            args.append(session_id)
        return [
            Attempt(
                learner_id=r["learner_id"],
                question_id=r["question_id"],
                topic_id=r["topic_id"],
                correct=bool(r["correct"]),
                answered_at=datetime.fromisoformat(r["answered_at"]),
                session_id=r["session_id"],
            )
            for r in self.conn.execute(sql + " ORDER BY id", args)
        ]

    def review(self, learner_id: str, topic_id: str) -> ReviewState | None:
        row = self.conn.execute(
            "SELECT * FROM reviews WHERE learner_id = ? AND topic_id = ?", (learner_id, topic_id)
        ).fetchone()
        if row is None:
            return None
        return ReviewState(
            learner_id=learner_id,
            topic_id=topic_id,
            easiness=row["easiness"],
            interval_days=row["interval_days"],
            repetitions=row["repetitions"],
            due=datetime.fromisoformat(row["due"]),
        )

    def save_review(self, state: ReviewState) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT OR REPLACE INTO reviews VALUES (?, ?, ?, ?, ?, ?)",
                (
                    state.learner_id,
                    state.topic_id,
                    state.easiness,
                    state.interval_days,
                    state.repetitions,
                    state.due.isoformat(),
                ),
            )

    def reviews(self, learner_id: str) -> list[ReviewState]:
        rows = self.conn.execute(
            "SELECT topic_id FROM reviews WHERE learner_id = ? ORDER BY due", (learner_id,)
        )
        return [s for r in rows if (s := self.review(learner_id, r["topic_id"]))]

    # safeguarding and audit ---------------------------------------------------------------
    def add_escalation(
        self, learner_id: str, at: datetime, category: str, session: str | None
    ) -> int:
        with self.tx() as c:
            cur = c.execute(
                "INSERT INTO escalations (learner_id, raised_at, category, session_id) "
                "VALUES (?, ?, ?, ?)",
                (learner_id, at.isoformat(), category, session),
            )
        return int(cur.lastrowid)

    def escalations(self, learner_id: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT * FROM escalations WHERE learner_id = ?", (learner_id,)
        ).fetchall()

    def audit(self, at: datetime, learner_id: str | None, action: str, detail: dict) -> None:
        with self.tx() as c:
            c.execute(
                "INSERT INTO audit_log (at, learner_id, action, detail) VALUES (?, ?, ?, ?)",
                (at.isoformat(), learner_id, action, json.dumps(detail, sort_keys=True)),
            )

    def audit_entries(self, learner_id: str | None = None) -> list[sqlite3.Row]:
        if learner_id is None:
            return self.conn.execute("SELECT * FROM audit_log ORDER BY id").fetchall()
        return self.conn.execute(
            "SELECT * FROM audit_log WHERE learner_id = ? ORDER BY id", (learner_id,)
        ).fetchall()


def _item(row: sqlite3.Row) -> MemoryItem:
    return MemoryItem(
        id=row["id"],
        learner_id=row["learner_id"],
        kind=MemoryKind(row["kind"]),
        text=row["text"],
        slot=row["slot"],
        topic_id=row["topic_id"],
        importance=row["importance"],
        created_at=datetime.fromisoformat(row["created_at"]),
        last_used_at=datetime.fromisoformat(row["last_used_at"]) if row["last_used_at"] else None,
        use_count=row["use_count"],
        superseded_by=row["superseded_by"],
        session_id=row["session_id"],
    )

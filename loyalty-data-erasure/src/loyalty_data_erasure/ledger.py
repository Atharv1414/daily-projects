"""The record of requests, and the tombstones that stop erased data from coming back.

It is a separate file from the keystore, because the two need opposite treatment in a disaster:
restoring an old keystore brings shredded keys back, and only a ledger that was NOT restored knows
which ones to shred again. It holds keyed hashes and random ids, no names and no contact details.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path

from .errors import NotAllowed, SubjectNotFound
from .identifiers import Kind
from .keystore import connect

SCHEMA = """
create table if not exists request (
    id          integer primary key,
    received_on text not null,
    due_on      text not null,
    status      text not null,
    subjects    text not null,
    note        text,
    erased_at   text
) strict;
create table if not exists step (
    request_id integer not null references request,
    name       text not null,
    done_at    text not null,
    detail     text not null,
    primary key (request_id, name)
) strict, without rowid;
create table if not exists tombstone (
    idx        blob not null primary key,
    kind       text not null,
    erased_at  text not null,
    request_id integer not null references request
) strict, without rowid;
create table if not exists erased_subject (
    subject_id text primary key,
    request_id integer not null references request
) strict, without rowid;
create table if not exists hold (
    subject_id text primary key,
    reason     text not null
) strict, without rowid;
"""


class Status(StrEnum):
    RECEIVED = "received"
    ON_HOLD = "on hold"
    SHREDDED = "shredded"
    ERASED = "erased"


@dataclass(frozen=True)
class Request:
    id: int
    received_on: date
    due_on: date
    status: Status
    subjects: tuple[str, ...]
    note: str | None
    erased_at: datetime | None


class Ledger:
    def __init__(self, path: Path) -> None:
        self.db = connect(path)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def open(self, received_on: date, due_on: date, subjects: Iterable[str]) -> Request:
        (request_id,) = self.db.execute(
            "insert into request (received_on, due_on, status, subjects) values (?, ?, ?, ?)"
            " returning id",
            (received_on.isoformat(), due_on.isoformat(), Status.RECEIVED, json.dumps([*subjects])),
        ).fetchone()
        return self.get(request_id)

    def get(self, request_id: int) -> Request:
        row = self.db.execute("select * from request where id = ?", (request_id,)).fetchone()
        if row is None:
            raise SubjectNotFound(f"There is no request {request_id}")
        number, received, due, status, subjects, note, erased = row
        return Request(
            number,
            date.fromisoformat(received),
            date.fromisoformat(due),
            Status(status),
            tuple(json.loads(subjects)),
            note,
            datetime.fromisoformat(erased) if erased else None,
        )

    def with_status(self, *statuses: Status) -> list[Request]:
        marks = ", ".join("?" * len(statuses))
        rows = self.db.execute(
            f"select id from request where status in ({marks}) order by id", statuses
        )
        return [self.get(r[0]) for r in rows.fetchall()]

    def set_status(self, request_id: int, status: Status, note: str | None = None) -> None:
        self.db.execute(
            "update request set status = ?, note = ? where id = ?", (status, note, request_id)
        )

    def record(self, request_id: int, name: str, at: datetime, detail: dict) -> None:
        self.db.execute(
            "insert or replace into step values (?, ?, ?, ?)",
            (request_id, name, at.isoformat(), json.dumps(detail)),
        )

    def steps(self, request_id: int) -> dict[str, dict]:
        rows = self.db.execute(
            "select name, done_at, detail from step where request_id = ? order by done_at, name",
            (request_id,),
        )
        return {name: {"at": at, **json.loads(detail)} for name, at, detail in rows}

    # Tombstones

    def bury(self, request: Request, at: datetime, indexes: Iterable[tuple[bytes, Kind]]) -> None:
        """One transaction: from here on, loads refuse this person's older records."""
        self.db.execute("begin immediate")
        try:
            # The time never moves on a retry, or records made in between would be refused too.
            self.db.execute(
                "update request set erased_at = coalesce(erased_at, ?) where id = ?",
                (at.isoformat(), request.id),
            )
            (when,) = self.db.execute(
                "select erased_at from request where id = ?", (request.id,)
            ).fetchone()
            self.db.executemany(
                "insert into tombstone values (?, ?, ?, ?) on conflict (idx) do update"
                " set erased_at = excluded.erased_at, request_id = excluded.request_id",
                [(idx, kind, when, request.id) for idx, kind in indexes],
            )
            self.db.executemany(
                "insert or ignore into erased_subject values (?, ?)",
                [(s, request.id) for s in request.subjects],
            )
        except BaseException:
            self.db.execute("rollback")
            raise
        self.db.execute("commit")

    def tombstones(self, request_ids: Iterable[int] | None = None) -> dict[bytes, datetime]:
        rows = self.db.execute("select idx, erased_at, request_id from tombstone").fetchall()
        wanted = None if request_ids is None else set(request_ids)
        return {
            idx: datetime.fromisoformat(at)
            for idx, at, request_id in rows
            if wanted is None or request_id in wanted
        }

    def erased_subjects(self) -> dict[str, int]:
        return dict(self.db.execute("select subject_id, request_id from erased_subject"))

    # Legal holds

    def place_hold(self, subject_id: str, reason: str) -> None:
        self.db.execute("insert or replace into hold values (?, ?)", (subject_id, reason))

    def release_hold(self, subject_id: str) -> None:
        if not self.db.execute("delete from hold where subject_id = ?", (subject_id,)).rowcount:
            raise NotAllowed("There is no hold on this subject")

    def hold_on(self, subject_ids: Iterable[str]) -> str | None:
        for subject_id in subject_ids:
            row = self.db.execute(
                "select reason from hold where subject_id = ?", (subject_id,)
            ).fetchone()
            if row:
                return row[0]
        return None

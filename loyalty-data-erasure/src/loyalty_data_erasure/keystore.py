"""Who is who, and their keys. The only place that can turn an email into a person."""

from __future__ import annotations

import secrets
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from .crypto import MasterKey
from .errors import KeyShredded, SubjectNotFound
from .identifiers import STRONG, Kind

SCHEMA = """
create table if not exists subject_key (
    subject_id text primary key,
    wrapped    blob not null
) strict, without rowid;

-- A strong identifier leads to one person, a phone number possibly to several.
create table if not exists identifier (
    idx        blob not null,
    kind       text not null check (kind in ('email', 'card', 'phone')),
    subject_id text not null references subject_key on delete cascade,
    primary key (idx, subject_id)
) strict, without rowid;
create unique index if not exists one_owner on identifier (idx) where kind <> 'phone';
create index if not exists by_subject on identifier (subject_id);

-- Two subjects that turned out to be one person. Files written earlier keep the old id.
create table if not exists same_person (
    subject_id text not null references subject_key on delete cascade,
    other_id   text not null references subject_key on delete cascade,
    primary key (subject_id, other_id)
) strict, without rowid;

-- Records of one person that quote an identifier of another.
create table if not exists mention (
    idx       blob not null,
    dataset   text not null,
    record_id text not null,
    primary key (idx, dataset, record_id)
) strict, without rowid;
"""


def connect(path: Path) -> sqlite3.Connection:
    """secure_delete overwrites deleted rows with zeros. By default SQLite only marks the space as
    free, and a "deleted" key would stay in the file. WAL is avoided for the same reason."""
    connection = sqlite3.connect(path, isolation_level=None)
    connection.execute("pragma foreign_keys = on")
    connection.execute("pragma secure_delete = on")
    connection.execute("pragma journal_mode = delete")
    return connection


class Keystore:
    def __init__(self, path: Path, master: MasterKey) -> None:
        self.path = path
        self.master = master
        self.db = connect(path)
        self.db.executescript(SCHEMA)
        self._keys: dict[str, bytes] = {}

    def close(self) -> None:
        self.db.close()

    # Looking up

    def owner(self, idx: bytes) -> str | None:
        row = self.db.execute(
            "select subject_id from identifier where idx = ? and kind <> 'phone'", (idx,)
        ).fetchone()
        return row[0] if row else None

    def owners(self, kind: Kind) -> dict[bytes, str]:
        return dict(
            self.db.execute("select idx, subject_id from identifier where kind = ?", (kind,))
        )

    def resolve(self, kind: Kind, normalised: str) -> list[str]:
        """Every subject id of the person with this identifier, however many sign-ups they had."""
        if kind not in STRONG:
            raise SubjectNotFound("A phone number is not enough to identify one person")
        first = self.owner(self.master.blind_index(kind, normalised))
        if first is None:
            raise SubjectNotFound(f"No live subject has this {kind}")
        return self.person(first)

    def person(self, subject_id: str) -> list[str]:
        rows = self.db.execute(
            """
            with recursive linked(id) as (
                values (?)
                union
                select iif(s.subject_id = linked.id, s.other_id, s.subject_id)
                from same_person as s
                join linked on linked.id in (s.subject_id, s.other_id)
            )
            select id from linked order by id
            """,
            (subject_id,),
        )
        return [r[0] for r in rows]

    def canonical(self) -> dict[str, str]:
        """For subjects with links only: which id stands for the person."""
        linked = {s for row in self.db.execute("select * from same_person") for s in row}
        return {s: self.person(s)[0] for s in linked}

    def indexes(self, subject_ids: Iterable[str]) -> list[tuple[bytes, Kind]]:
        rows = []
        for subject_id in subject_ids:
            rows += self.db.execute(
                "select idx, kind from identifier where subject_id = ?", (subject_id,)
            )
        return [(idx, Kind(kind)) for idx, kind in dict(rows).items()]

    def live(self) -> set[str]:
        return {r[0] for r in self.db.execute("select subject_id from subject_key")}

    def key(self, subject_id: str) -> bytes:
        if subject_id not in self._keys:
            row = self.db.execute(
                "select wrapped from subject_key where subject_id = ?", (subject_id,)
            ).fetchone()
            if row is None:
                raise KeyShredded(subject_id)
            self._keys[subject_id] = self.master.unwrap(subject_id, row[0])
        return self._keys[subject_id]

    def wrapped(self, subject_ids: Iterable[str]) -> list[bytes]:
        rows = (
            self.db.execute("select wrapped from subject_key where subject_id = ?", (s,)).fetchone()
            for s in subject_ids
        )
        return [r[0] for r in rows if r]

    def on_disk(self, wrapped: Iterable[bytes]) -> bool:
        """Whether the bytes of a deleted key are still in the file, whatever SQLite says."""
        content = self.path.read_bytes()
        return any(key in content for key in wrapped)

    def mentions(self, indexes: Iterable[bytes]) -> set[tuple[str, str]]:
        found: set[tuple[str, str]] = set()
        for idx in indexes:
            found.update(
                self.db.execute("select dataset, record_id from mention where idx = ?", (idx,))
            )
        return found

    # Changing

    def enrol(self, identifiers: dict[Kind, bytes]) -> str:
        """Finds or creates the subject behind a sign-up and attaches its identifiers.

        When the email belongs to one subject and the card to another, the sign-up proves that
        they are one person, and the two are linked.
        """
        strong = [identifiers[k] for k in STRONG if k in identifiers]
        known = sorted({s for s in map(self.owner, strong) if s})
        if known:
            subject_id = known[0]
            for other in known[1:]:
                self.db.execute(
                    "insert or ignore into same_person values (?, ?)", (subject_id, other)
                )
        else:
            subject_id = f"s_{secrets.token_hex(8)}"
            key, wrapped = self.master.new_data_key(subject_id)
            self.db.execute("insert into subject_key values (?, ?)", (subject_id, wrapped))
            self._keys[subject_id] = key
        for kind, idx in identifiers.items():
            if kind is Kind.PHONE or self.owner(idx) is None:
                self.db.execute(
                    "insert or ignore into identifier values (?, ?, ?)", (idx, kind, subject_id)
                )
        return subject_id

    def add_mention(self, idx: bytes, dataset: str, record_id: str) -> None:
        self.db.execute("insert or ignore into mention values (?, ?, ?)", (idx, dataset, record_id))

    def shred(self, subject_ids: Iterable[str]) -> int:
        """Deletes the keys. Identifiers and links go with them."""
        gone = 0
        for subject_id in subject_ids:
            self._keys.pop(subject_id, None)
            gone += self.db.execute(
                "delete from subject_key where subject_id = ?", (subject_id,)
            ).rowcount
        return gone

    def forget_mentions(self, indexes: Iterable[bytes]) -> None:
        self.db.executemany("delete from mention where idx = ?", ((i,) for i in indexes))

    def others_with(self, idx: bytes, leaving: set[str]) -> bool:
        rows = self.db.execute("select subject_id from identifier where idx = ?", (idx,))
        return any(r[0] not in leaving for r in rows)

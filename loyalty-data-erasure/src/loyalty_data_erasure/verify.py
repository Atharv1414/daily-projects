"""Looks for what should be gone, without needing to know what it was.

By the time this runs the person's details no longer exist anywhere, so there is nothing to search
for. Instead it pulls every email, card and phone number out of every file, hashes each with the
same keyed hash, and compares the results with the tombstones.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc

from . import bronze, crypto
from .config import ENCRYPTED_COLUMNS, POLICIES, Lake
from .identifiers import find
from .keystore import Keystore

TEXT = {".csv", ".json", ".jsonl", ".txt", ".log"}


@dataclass
class Findings:
    residues: list[str] = field(default_factory=list)
    """Where something was found. Says the place and the kind, never the value."""
    files: int = 0
    values: int = 0

    @property
    def clean(self) -> bool:
        return not self.residues


class Verifier:
    def __init__(self, lake: Lake, keystore: Keystore) -> None:
        self.lake = lake
        self.keystore = keystore

    def check(self, subjects: set[str], indexes: set[bytes]) -> Findings:
        findings = Findings()
        if alive := subjects & self.keystore.live():
            findings.residues.append(f"keystore: {len(alive)} keys still exist")
        known_bronze = {p for d in POLICIES for p in self.lake.files(d)}
        for path in sorted(p for p in self.lake.root.rglob("*") if p.is_file()):
            if path in (self.lake.lock, self.lake.master_key, self.lake.keystore, self.lake.ledger):
                continue  # Hold no details: keys, hashes and random ids. Live keys: see above.
            findings.files += 1
            place = str(path.relative_to(self.lake.root))
            if path in known_bronze:
                values = self._bronze(path, subjects, findings, place)
            elif path.suffix == ".duckdb":
                values = self._tables(path, subjects, findings, place)
            elif path.suffix in TEXT:
                values = iter([path.read_text(errors="replace")])
            else:
                # Not "probably fine". A file nobody can read is a file nobody has checked.
                findings.residues.append(f"{place}: file type cannot be checked")
                continue
            self._scan(values, indexes, findings, place)
        return findings

    def _scan(
        self, values: Iterable[str], indexes: set[bytes], findings: Findings, place: str
    ) -> None:
        for text in values:
            findings.values += 1
            for kind, value, _ in find(text):
                if self.keystore.master.blind_index(kind, value) in indexes:
                    findings.residues.append(f"{place}: an erased {kind}")

    def _bronze(
        self, path: Path, subjects: set[str], findings: Findings, place: str
    ) -> Iterator[str]:
        table = bronze.read(path)
        self._ids(table["subject_id"], subjects, findings, place)
        yield from _distinct_strings(table)
        for column in ENCRYPTED_COLUMNS[path.parent.name]:
            rows = zip(
                table["subject_id"].to_pylist(),
                table["record_id"].to_pylist(),
                table[column].to_pylist(),
                strict=True,
            )
            for subject_id, record_id, blob in rows:
                if subject_id not in subjects:
                    where = crypto.context(subject_id, column, record_id)
                    yield crypto.decrypt(self.keystore.key(subject_id), blob, where)

    def _tables(
        self, path: Path, subjects: set[str], findings: Findings, place: str
    ) -> Iterator[str]:
        with duckdb.connect(str(path), read_only=True) as con:
            for (name,) in con.execute("select table_name from duckdb_tables()").fetchall():
                table = con.sql(f'select * from "{name}"').to_arrow_table()
                if "member_id" in table.column_names:
                    self._ids(table["member_id"], subjects, findings, f"{place}/{name}")
                yield from _distinct_strings(table)

    @staticmethod
    def _ids(column: pa.ChunkedArray, subjects: set[str], findings: Findings, place: str) -> None:
        wanted = pa.array(sorted(subjects), pa.string())
        if rows := pc.sum(pc.is_in(column, value_set=wanted)).as_py():
            findings.residues.append(f"{place}: {rows} rows of an erased subject")


def _distinct_strings(table: pa.Table) -> Iterator[str]:
    for field_ in table.schema:
        if pa.types.is_string(field_.type) and not field_.name.endswith("_id"):
            yield from (v for v in pc.unique(table[field_.name]).to_pylist() if v)

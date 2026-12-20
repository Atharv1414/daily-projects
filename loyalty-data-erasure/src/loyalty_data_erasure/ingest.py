"""Landing files to bronze Parquet. Personal fields are encrypted before they are written."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.csv as pa_csv
import pyarrow.parquet as pq

from . import bronze, crypto
from .config import Lake
from .identifiers import NORMALISERS, STRONG, Kind, find, introduced, redact
from .keystore import Keystore
from .ledger import Ledger


@dataclass
class LoadReport:
    loaded: Counter = field(default_factory=Counter)
    suppressed: Counter = field(default_factory=Counter)
    """Records refused because their owner was erased after they were made."""
    unlinked: Counter = field(default_factory=Counter)
    """Records kept without a person: guests, unknown cards, erased members."""
    rejected: Counter = field(default_factory=Counter)
    skipped: list[str] = field(default_factory=list)


class Loader:
    def __init__(self, lake: Lake, keystore: Keystore, ledger: Ledger) -> None:
        self.lake = lake
        self.keystore = keystore
        self.ledger = ledger
        self.tombstones = ledger.tombstones()

    def load_all(self) -> LoadReport:
        report = LoadReport()
        for folder in sorted(p for p in self.lake.landing.iterdir() if p.is_dir()):
            self.load(folder, report)
        return report

    def load(self, folder: Path, report: LoadReport) -> None:
        """Loads one batch and then deletes its landing files, which hold everything in clear.

        Each dataset's file appears by rename, so a load that died half-way can be run again: what
        is there is skipped, and the sign-ups resolve to the subjects they resolved to before.
        Sign-ups go first because the other datasets look people up by what sign-ups registered.
        """
        loaders = {
            "profiles": (folder / "profiles.jsonl", self._profiles),
            "receipts": (folder / "receipts.csv", self._receipts),
            "tickets": (folder / "tickets.jsonl", self._tickets),
            "marketing": (folder / "marketing.parquet", self._marketing),
        }
        for dataset, (source, loader) in loaders.items():
            target = self.lake.bronze / dataset / f"{folder.name}.parquet"
            if target.exists():
                report.skipped.append(f"{dataset}/{folder.name}")
            elif source.exists():
                self.keystore.db.execute("begin immediate")
                try:
                    table = loader(source, report)
                except BaseException:
                    self.keystore.db.execute("rollback")
                    raise
                self.keystore.db.execute("commit")
                bronze.write(target, table)
                report.loaded[dataset] += table.num_rows
        shutil.rmtree(folder)

    def _index(self, kind: Kind, raw: str | None) -> bytes | None:
        value = NORMALISERS[kind](raw) if raw else None
        return self.keystore.master.blind_index(kind, value) if value else None

    def _is_buried(self, indexes: Iterable[bytes], made_at: datetime) -> bool:
        """True for a record made before its owner was erased. A record made afterwards is a new
        relationship: somebody who comes back is a customer again."""
        return any(i in self.tombstones and made_at <= self.tombstones[i] for i in indexes)

    def _seal(self, subject_id: str, record_id: str, column: str, text: str) -> bytes:
        where = crypto.context(subject_id, column, record_id)
        return crypto.encrypt(self.keystore.key(subject_id), text, where)

    def _profiles(self, source: Path, report: LoadReport) -> pa.Table:
        rows = []
        for raw in _read_jsonl(source):
            found = {k: self._index(k, raw[k]) for k in Kind}
            indexes = {k: i for k, i in found.items() if i}
            if not any(k in indexes for k in STRONG):
                # Only the count is kept. A file of rejected sign-ups would be a hidden copy.
                report.rejected["profiles"] += 1
                continue
            made_at = datetime.fromisoformat(raw["created_at"])
            if self._is_buried([indexes[k] for k in STRONG if k in indexes], made_at):
                report.suppressed["profiles"] += 1
                continue
            subject_id = self.keystore.enrol(indexes)
            sealed = {
                c: self._seal(subject_id, raw["record_id"], c, raw[c].strip())
                for c in ("name", "email", "phone", "card")
            }
            rows.append(
                {
                    "record_id": raw["record_id"],
                    "subject_id": subject_id,
                    "created_at": made_at,
                    "postcode_area": raw["postcode_area"],
                    "birth_year": raw["birth_year"],
                    **sealed,
                }
            )
        return pa.Table.from_pylist(rows, schema=bronze.SCHEMAS["profiles"])

    def _tickets(self, source: Path, report: LoadReport) -> pa.Table:
        rows = []
        for raw in _read_jsonl(source):
            idx = self._index(Kind.EMAIL, raw["email"])
            made_at = datetime.fromisoformat(raw["created_at"])
            subject_id = self.keystore.owner(idx) if idx else None
            if idx and self._is_buried([idx], made_at):
                report.suppressed["tickets"] += 1
                continue
            if subject_id is None:
                report.rejected["tickets"] += 1
                continue
            body = self._drop_erased(raw["body"], made_at)
            self._note_mentions(body, subject_id, raw["record_id"])
            rows.append(
                {
                    "record_id": raw["record_id"],
                    "subject_id": subject_id,
                    "created_at": made_at,
                    "topic": raw["topic"],
                    "body": self._seal(subject_id, raw["record_id"], "body", body),
                    "redacted": redact(body, names=introduced(body)),
                }
            )
        return pa.Table.from_pylist(rows, schema=bronze.SCHEMAS["tickets"])

    def _drop_erased(self, body: str, made_at: datetime) -> str:
        """A late ticket may quote somebody who has been erased since."""
        for kind, value, (start, end) in sorted(find(body), key=lambda f: f[2], reverse=True):
            if self._is_buried([self.keystore.master.blind_index(kind, value)], made_at):
                body = f"{body[:start]}[erased]{body[end:]}"
        return body

    def _note_mentions(self, body: str, subject_id: str, record_id: str) -> None:
        mine = set(self.keystore.person(subject_id))
        for kind, value, _ in find(body):
            idx = self.keystore.master.blind_index(kind, value)
            owner = self.keystore.owner(idx)
            if owner and owner not in mine:
                self.keystore.add_mention(idx, "tickets", record_id)

    def _marketing(self, source: Path, report: LoadReport) -> pa.Table:
        table = pq.read_table(source)
        subjects, buried = self._link(table, "email", Kind.EMAIL)
        keep = pc.and_(pc.is_valid(subjects), pc.invert(buried))
        report.suppressed["marketing"] += pc.sum(buried).as_py() or 0
        table = table.append_column("subject_id", subjects).filter(keep)
        return table.select(bronze.SCHEMAS["marketing"].names).cast(bronze.SCHEMAS["marketing"])

    def _receipts(self, source: Path, report: LoadReport) -> pa.Table:
        table = pa_csv.read_csv(
            source, convert_options=pa_csv.ConvertOptions(column_types={"card": pa.string()})
        )
        subjects, buried = self._link(table, "card", Kind.CARD)
        # The sale happened, so the receipt stays. The person does not.
        subjects = pc.if_else(buried, None, subjects)
        day = pc.floor_temporal(table["created_at"], unit="day")
        created = pc.if_else(buried, day, table["created_at"])
        report.unlinked["receipts"] += subjects.null_count
        table = table.append_column("subject_id", subjects)
        table = table.set_column(table.schema.get_field_index("created_at"), "created_at", created)
        return table.select(bronze.SCHEMAS["receipts"].names).cast(bronze.SCHEMAS["receipts"])

    def _link(self, table: pa.Table, column: str, kind: Kind) -> tuple[pa.Array, pa.Array]:
        """The subject of every row, and whether the row is older than its owner's erasure."""
        owners = self.keystore.owners(kind)
        # Hash each distinct value once: a card appears on many receipts.
        index = {raw: self._index(kind, raw) for raw in pc.unique(table[column]).to_pylist()}
        values = table[column].to_pylist()
        subjects = pa.array((owners.get(index[v]) for v in values), pa.string())
        if not self.tombstones:
            return subjects, pa.array([False] * len(values))
        times = table["created_at"].to_pylist()
        buried = (
            (i := index[v]) is not None and self._is_buried([i], t)
            for v, t in zip(values, times, strict=True)
        )
        return subjects, pa.array(buried, pa.bool_())


def _read_jsonl(path: Path) -> Iterable[dict]:
    with path.open() as handle:
        for line in handle:
            yield json.loads(line)

"""Rewrites the files that still hold rows of shredded subjects."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

import pyarrow as pa
import pyarrow.compute as pc

from . import bronze, crypto
from .config import POLICIES, Action, Lake
from .identifiers import find, introduced, redact
from .keystore import Keystore


@dataclass
class SweepReport:
    files_read: int = 0
    files_rewritten: int = 0
    bytes_rewritten: int = 0
    deleted: Counter = field(default_factory=Counter)
    unlinked: Counter = field(default_factory=Counter)
    edited: Counter = field(default_factory=Counter)

    def as_dict(self) -> dict:
        return {
            "files_read": self.files_read,
            "files_rewritten": self.files_rewritten,
            "bytes_rewritten": self.bytes_rewritten,
            "deleted": dict(self.deleted),
            "unlinked": dict(self.unlinked),
            "edited": dict(self.edited),
        }


def sweep(
    lake: Lake,
    keystore: Keystore,
    subjects: set[str],
    indexes: set[bytes],
    mentions: set[tuple[str, str]],
) -> SweepReport:
    """Goes through every file once, for any number of people. One person and five hundred people
    cost nearly the same, which is why erasures are swept together."""
    report = SweepReport()
    wanted = pa.array(sorted(subjects), pa.string())
    for dataset, policy in POLICIES.items():
        quoted = {record for d, record in mentions if d == dataset}
        for path in lake.files(dataset):
            report.files_read += 1
            ids = bronze.read(path, ["record_id", "subject_id"])
            hit = pc.fill_null(pc.is_in(ids["subject_id"], value_set=wanted), False)
            rows = pc.sum(hit).as_py() or 0
            edits = quoted.intersection(ids["record_id"].to_pylist()) if quoted else set()
            if not rows and not edits:
                continue
            table = bronze.read(path)
            if policy.action is Action.DELETE:
                table = table.filter(pc.invert(hit))
                report.deleted[dataset] += rows
            else:
                table = _unlink(table, hit)
                report.unlinked[dataset] += rows
            if edits:
                table, changed = _edit_mentions(table, edits, indexes, keystore)
                report.edited[dataset] += changed
            bronze.write(path, table)
            report.files_rewritten += 1
            report.bytes_rewritten += path.stat().st_size
    return report


def _unlink(table: pa.Table, hit: pa.ChunkedArray) -> pa.Table:
    """Removes the person, and the time of day: with a till receipt or a bank statement in hand,
    the exact second would be enough to find the row again."""
    subject = pc.if_else(hit, pa.scalar(None, pa.string()), table["subject_id"])
    day = pc.floor_temporal(table["created_at"], unit="day")
    created = pc.if_else(hit, day, table["created_at"])
    for name, values in (("subject_id", subject), ("created_at", created)):
        position = table.schema.get_field_index(name)
        table = table.set_column(position, table.schema.field(name), values)
    return table


def _edit_mentions(
    table: pa.Table, records: set[str], indexes: set[bytes], keystore: Keystore
) -> tuple[pa.Table, int]:
    """Other people's tickets stay, without the erased person's details in them."""
    rows = table.to_pylist()
    changed = 0
    for row in rows:
        if row["record_id"] not in records:
            continue
        key = keystore.key(row["subject_id"])
        where = crypto.context(row["subject_id"], "body", row["record_id"])
        body = crypto.decrypt(key, row["body"], where)
        spans = [
            span
            for kind, value, span in find(body)
            if keystore.master.blind_index(kind, value) in indexes
        ]
        for start, end in sorted(spans, reverse=True):
            body = f"{body[:start]}[erased]{body[end:]}"
        if spans:
            row["body"] = crypto.encrypt(key, body, where)
            row["redacted"] = redact(body, names=introduced(body))
            changed += 1
    return pa.Table.from_pylist(rows, schema=table.schema), changed

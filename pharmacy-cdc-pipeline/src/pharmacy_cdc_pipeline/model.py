"""Domain model shared by every layer: change events, table definitions and errors."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class Op(StrEnum):
    """What a change-log entry records."""

    INSERT = "I"
    UPDATE = "U"
    DELETE = "D"
    COMMIT = "C"  # end of a source transaction
    SCHEMA = "S"  # DDL: a table's column list changed
    WATERMARK = "W"  # snapshot low/high watermark (DBLog algorithm)
    READ = "R"  # a row read by the incremental snapshot, not from the log

    @property
    def is_row_change(self) -> bool:
        return self in (Op.INSERT, Op.UPDATE, Op.DELETE, Op.READ)


@dataclass(frozen=True, slots=True)
class ChangeEvent:
    """One entry of the source's change log, as the pipeline sees it.

    ``prev_lsn`` is the LSN of the entry the reader returned just before this one. The consumer
    uses it to prove it has seen an unbroken sequence, even if the log has gaps.
    """

    lsn: int
    prev_lsn: int
    txid: int
    table: str
    op: Op
    key: tuple[Any, ...]
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    commit_ts: datetime

    @property
    def key_json(self) -> str:
        return json.dumps(list(self.key), separators=(",", ":"))

    def with_lsn(self, lsn: int) -> ChangeEvent:
        return ChangeEvent(
            lsn,
            lsn,
            self.txid,
            self.table,
            self.op,
            self.key,
            self.before,
            self.after,
            self.commit_ts,
        )


@dataclass(frozen=True, slots=True)
class TableSpec:
    """A replicated table: its key, its columns (with SQL types) and its personal data."""

    name: str
    key: tuple[str, ...]
    columns: dict[str, str]
    pii: frozenset[str] = field(default_factory=frozenset)
    erase_on_delete: bool = False

    @property
    def non_key(self) -> list[str]:
        return [c for c in self.columns if c not in self.key]


# The dispensing system's tables, in dependency order (parents first).
TABLES: dict[str, TableSpec] = {
    spec.name: spec
    for spec in (
        TableSpec(
            "pharmacy",
            ("pharmacy_id",),
            {"pharmacy_id": "INTEGER", "ods_code": "TEXT", "name": "TEXT", "region": "TEXT"},
        ),
        TableSpec(
            "patient",
            ("patient_id",),
            {
                "patient_id": "INTEGER",
                "nhs_number": "TEXT",
                "full_name": "TEXT",
                "postcode": "TEXT",
                "date_of_birth": "TEXT",
            },
            pii=frozenset({"nhs_number", "full_name", "postcode", "date_of_birth"}),
            erase_on_delete=True,
        ),
        TableSpec(
            "prescription",
            ("rx_id",),
            {
                "rx_id": "INTEGER",
                "patient_id": "INTEGER",
                "pharmacy_id": "INTEGER",
                "prescriber": "TEXT",
                "status": "TEXT",
                "received_at": "TEXT",
                "dispensed_at": "TEXT",
                "collected_at": "TEXT",
            },
        ),
        TableSpec(
            "rx_item",
            ("item_id",),
            {
                "item_id": "INTEGER",
                "rx_id": "INTEGER",
                "drug_code": "TEXT",
                "quantity": "INTEGER",
                "owing": "INTEGER",
            },
        ),
        TableSpec(
            "stock",
            ("pharmacy_id", "drug_code"),
            {"pharmacy_id": "INTEGER", "drug_code": "TEXT", "on_hand": "INTEGER"},
        ),
    )
}


class PipelineError(Exception):
    """Base class for pipeline failures."""


class SequenceGapError(PipelineError):
    """The consumer received events that do not continue from what it last applied."""


class IncompatibleSchemaError(PipelineError):
    """A schema change cannot be applied to the warehouse without a resnapshot."""

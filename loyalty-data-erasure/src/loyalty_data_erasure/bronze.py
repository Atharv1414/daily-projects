"""Writing and rewriting Parquet files. A file is replaced whole or not at all."""

from __future__ import annotations

import os
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

_COMMON = [
    ("record_id", pa.string()),
    ("subject_id", pa.string()),
    ("created_at", pa.timestamp("s")),
]
SCHEMAS = {
    "profiles": pa.schema(
        [
            *_COMMON,
            ("name", pa.binary()),
            ("email", pa.binary()),
            ("phone", pa.binary()),
            ("card", pa.binary()),
            ("postcode_area", pa.string()),
            ("birth_year", pa.int32()),
        ]
    ),
    "tickets": pa.schema(
        [*_COMMON, ("topic", pa.string()), ("body", pa.binary()), ("redacted", pa.string())]
    ),
    "marketing": pa.schema([*_COMMON, ("campaign", pa.string()), ("event", pa.string())]),
    "receipts": pa.schema(
        [*_COMMON, ("store", pa.string()), ("items", pa.int32()), ("total_pence", pa.int64())]
    ),
}


def write(path: Path, table: pa.Table) -> None:
    """Writes beside the target, flushes to disk, then renames. Readers see the old file or the new
    one. A crash leaves a .tmp file that the next write replaces."""
    temporary = path.with_suffix(".tmp")
    pq.write_table(table, temporary, compression="zstd")
    with temporary.open("rb") as handle:
        os.fsync(handle.fileno())
    temporary.replace(path)


def read(path: Path, columns: list[str] | None = None) -> pa.Table:
    return pq.read_table(path, columns=columns)


def remove_leftovers(folder: Path) -> None:
    """Half-written files of a crashed run. Only called while holding the lock."""
    for path in folder.rglob("*.tmp"):
        path.unlink()

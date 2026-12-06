"""Source-to-warehouse reconciliation with bucketed checksums.

Each live row is hashed (MD5 of its canonical JSON) and the hashes are XOR-folded into buckets
by key. Comparing 64 bucket checksums tells us which slices differ without shipping every row;
only differing buckets are compared row by row. The same technique (Merkle-style range hashes)
is how tools like pt-table-checksum and Cassandra repair find drift between replicas.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from typing import Any

from .model import TABLES
from .source import SourceDatabase
from .warehouse import Warehouse

BUCKETS = 64


def _canonical(row: dict[str, Any], columns: list[str]) -> str:
    return json.dumps([row.get(c) for c in columns], separators=(",", ":"), default=str)


def _digest(text: str) -> int:
    return int.from_bytes(hashlib.md5(text.encode(), usedforsecurity=False).digest()[:8], "big")


def bucket_checksums(
    rows: list[dict[str, Any]], key: tuple[str, ...], columns: list[str]
) -> tuple[list[int], dict[tuple[Any, ...], int]]:
    buckets = [0] * BUCKETS
    by_key: dict[tuple[Any, ...], int] = {}
    for row in rows:
        k = tuple(row[c] for c in key)
        h = _digest(_canonical(row, columns))
        by_key[k] = h
        buckets[_digest(json.dumps(list(k), default=str)) % BUCKETS] ^= h
    return buckets, by_key


@dataclass
class TableReconciliation:
    table: str
    source_rows: int
    warehouse_rows: int
    buckets_differing: int
    missing: list[tuple[Any, ...]] = field(default_factory=list)
    extra: list[tuple[Any, ...]] = field(default_factory=list)
    different: list[tuple[Any, ...]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not (self.missing or self.extra or self.different)


def reconcile_table(
    source: SourceDatabase, warehouse: Warehouse, table: str
) -> TableReconciliation:
    spec = TABLES[table]
    columns = list(source.columns(table))
    src_rows = source.fetch_all(table)
    wh_rows = warehouse.live_rows(table)
    src_buckets, src_hash = bucket_checksums(src_rows, spec.key, columns)
    wh_buckets, wh_hash = bucket_checksums(wh_rows, spec.key, columns)
    differing = {i for i in range(BUCKETS) if src_buckets[i] != wh_buckets[i]}
    report = TableReconciliation(table, len(src_rows), len(wh_rows), len(differing))
    if not differing:
        return report

    def in_differing(k: tuple[Any, ...]) -> bool:
        return _digest(json.dumps(list(k), default=str)) % BUCKETS in differing

    for k, h in src_hash.items():
        if not in_differing(k):
            continue
        if k not in wh_hash:
            report.missing.append(k)
        elif wh_hash[k] != h:
            report.different.append(k)
    report.extra = [k for k in wh_hash if k not in src_hash and in_differing(k)]
    return report


def reconcile_all(source: SourceDatabase, warehouse: Warehouse) -> list[TableReconciliation]:
    return [reconcile_table(source, warehouse, t) for t in TABLES if t not in warehouse.halted()]

"""Table maintenance: small-file compaction, snapshot expiry and orphan-file cleanup."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass

import pyarrow as pa

from .errors import CommitConflictError
from .metadata import DataFile, TableMetadata
from .table import PendingCommit, Table


@dataclass(frozen=True)
class CompactionResult:
    partitions_rewritten: int
    files_removed: int
    files_added: int
    records: int


@dataclass(frozen=True)
class ExpiryResult:
    snapshots_expired: int
    data_files_deleted: int
    manifests_deleted: int


def prepare_compaction(table: Table, small_file_rows: int | None = None) -> PendingCommit | None:
    """Plan a bin-packing rewrite of small files, partition by partition.

    A file is "small" below ``small_file_rows`` (default: 75% of the table's
    target file size). Partitions with two or more small files are rewritten
    into as few target-sized, sorted files as possible. Row data is unchanged,
    so the commit is a ``replace``. Appends that land meanwhile do not conflict;
    a concurrent rewrite of the same files does.
    """
    start = table.refresh()
    threshold = small_file_rows or int(table.target_file_rows * 0.75)
    by_partition: dict[str, list[DataFile]] = defaultdict(list)
    for f in table.live_files(start):
        if f.record_count < threshold:
            by_partition[f.partition].append(f)
    groups = {p: files for p, files in sorted(by_partition.items()) if len(files) >= 2}
    if not groups:
        return None
    removed: list[DataFile] = []
    added: list[DataFile] = []
    for files in groups.values():
        data = pa.concat_tables(table.read_data_file(f, start.schema, start) for f in files)
        new_files = table.write_data_files(data, start)
        if sum(f.record_count for f in new_files) != sum(f.record_count for f in files):
            raise AssertionError("compaction changed the row count")  # pragma: no cover - invariant
        removed.extend(files)
        added.extend(new_files)

    def resolve(_meta: TableMetadata, current: list[DataFile]) -> list[DataFile]:
        live = {f.path for f in current}
        if any(f.path not in live for f in removed):
            raise CommitConflictError("files selected for compaction were changed by another commit")
        return removed

    return PendingCommit(
        table,
        "replace",
        added,
        resolve,
        {
            "partitions_rewritten": len(groups),
            "files_removed": len(removed),
            "files_added": len(added),
            "records": sum(f.record_count for f in removed),
        },
    )


def compact(table: Table, small_file_rows: int | None = None) -> CompactionResult | None:
    """Rewrite small files into target-sized ones. Returns ``None`` if there is nothing to do."""
    pending = prepare_compaction(table, small_file_rows)
    if pending is None:
        return None
    pending.commit()
    return CompactionResult(**pending.details)


def expire_snapshots(table: Table, retain_last: int = 1, older_than_ms: int | None = None) -> ExpiryResult:
    """Drop old snapshots and physically delete files only they referenced.

    The current snapshot and the ``retain_last`` most recent snapshots are always
    kept; if ``older_than_ms`` is given, anything newer than it is kept too. This
    is the step that makes a GDPR erasure final: until it runs, time travel can
    still reach deleted rows.
    """
    if retain_last < 1:
        raise ValueError("retain_last must be at least 1")
    plan: dict[str, object] = {}

    def apply(base: TableMetadata) -> TableMetadata:
        ordered = sorted(base.snapshots, key=lambda s: s.timestamp_ms)
        keep_ids = {s.snapshot_id for s in ordered[-retain_last:]}
        if base.current_snapshot_id is not None:
            keep_ids.add(base.current_snapshot_id)
        if older_than_ms is not None:
            keep_ids |= {s.snapshot_id for s in ordered if s.timestamp_ms >= older_than_ms}
        kept = tuple(s for s in base.snapshots if s.snapshot_id in keep_ids)
        expired = [s for s in base.snapshots if s.snapshot_id not in keep_ids]
        plan["kept"], plan["expired"] = kept, expired
        return base.evolve(
            snapshots=kept,
            snapshot_log=tuple((t, i) for t, i in base.snapshot_log if i in keep_ids),
            last_updated_ms=table._timestamp(base),
        )

    table.commit_metadata(apply)
    kept = plan["kept"]
    expired = plan["expired"]
    assert isinstance(kept, tuple) and isinstance(expired, list)
    if not expired:
        return ExpiryResult(0, 0, 0)
    referenced = {f.path for s in kept for f in table.read_manifest(s)}
    candidates = {f.path for s in expired for f in table.read_manifest(s)}
    data_deleted = table.delete_files(sorted(candidates - referenced))
    manifests_deleted = table.delete_files(s.manifest for s in expired)
    return ExpiryResult(len(expired), data_deleted, manifests_deleted)


def remove_orphan_files(table: Table, older_than_s: float = 3600) -> list[str]:
    """Delete data files no snapshot references, e.g. left by a writer that crashed before commit.

    Only files older than ``older_than_s`` are touched, so a write in progress
    (files written, commit not yet published) is never removed from under it.
    """
    meta = table.refresh()
    referenced = {f.path for s in meta.snapshots for f in table.read_manifest(s)}
    cutoff = time.time() - older_than_s
    orphans = []
    for path in sorted((table.location / "data").rglob("*.parquet")):
        rel = path.relative_to(table.location).as_posix()
        if rel not in referenced and path.stat().st_mtime <= cutoff:
            orphans.append(rel)
    table.delete_files(orphans)
    return orphans

"""The table: atomic commits, writes, deletes, schema evolution and time-travel reads."""

from __future__ import annotations

import os
import random
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .errors import (
    CommitConflictError,
    CommitRetriesExhaustedError,
    SnapshotNotFoundError,
    TableExistsError,
    TableNotFoundError,
)
from .expressions import BoundFilter, Filter
from .metadata import (
    DataFile,
    PartitionSpec,
    Snapshot,
    TableMetadata,
    manifest_from_json,
    manifest_to_json,
)
from .schema import TRIPS_SCHEMA, Schema

Clock = Callable[[], int]
Resolver = Callable[[TableMetadata, list[DataFile]], list[DataFile]]
"""Given the latest metadata and its live files, return the files this commit removes.

Raises :class:`CommitConflictError` when a concurrent change invalidates the operation.
"""

DEFAULT_TARGET_FILE_ROWS = 5_000


def _system_clock() -> int:
    return int(time.time() * 1000)


def column_stats(table: pa.Table, schema: Schema) -> dict[str, dict]:
    """Per-field min, max and null count, keyed by field id. Timestamps are stored as microseconds."""
    stats: dict[str, dict] = {}
    for f in schema.fields:
        column = table[f.name]
        if f.type == "timestamp":
            column = column.cast(pa.int64())
        mm = pc.min_max(column)
        stats[str(f.id)] = {"min": mm["min"].as_py(), "max": mm["max"].as_py(), "nulls": column.null_count}
    return stats


@dataclass
class ScanPlan:
    """The files a read will open, and how many were skipped by pruning."""

    table: Table
    metadata: TableMetadata
    snapshot: Snapshot | None
    schema: Schema
    filter: BoundFilter
    files: list[DataFile]
    total_files: int
    pruned_by_partition: int
    pruned_by_stats: int
    columns: list[str] | None = None

    @property
    def files_scanned(self) -> int:
        return len(self.files)

    def to_arrow(self) -> pa.Table:
        """Read the planned files, map them to the read schema and apply the exact filter."""
        parts = [self.table.read_data_file(f, self.schema, self.metadata) for f in self.files]
        data = pa.concat_tables(parts) if parts else self.schema.to_arrow().empty_table()
        mask = self.filter.mask(data)
        if mask is not None:
            data = data.filter(mask)
        return data.select(self.columns) if self.columns else data


@dataclass
class PendingCommit:
    """A prepared change: new files are already written, nothing is visible yet.

    ``commit()`` publishes it atomically. Splitting prepare from commit is what
    lets tests (and the demo) interleave two writers deterministically.
    """

    table: Table
    operation: str
    added: list[DataFile]
    resolve: Resolver
    details: dict[str, int] = field(default_factory=dict)

    def commit(self) -> Snapshot:
        return self.table.commit_files(self.operation, self.added, self.resolve)

    def abort(self) -> None:
        """Delete the files this operation wrote; they were never referenced by a snapshot."""
        self.table.delete_files(f.path for f in self.added)


class Table:
    """A partitioned table of immutable Parquet files with snapshot isolation.

    Several ``Table`` objects (in threads or processes) can point at the same
    location. Each commit is an optimistic transaction: plan against the latest
    version, write files, then try to create the next metadata version. If
    another writer got there first, the operation is re-validated against the
    new state and retried, or fails with :class:`CommitConflictError`.
    """

    def __init__(
        self,
        location: str | Path,
        *,
        clock: Clock | None = None,
        target_file_rows: int = DEFAULT_TARGET_FILE_ROWS,
        max_commit_retries: int = 20,
    ) -> None:
        self.location = Path(location)
        self.clock = clock or _system_clock
        self.target_file_rows = target_file_rows
        self.max_commit_retries = max_commit_retries
        self.commit_retries = 0
        """How many times this handle lost a race and retried (observability for the demo)."""
        self._metadata: TableMetadata | None = None

    # --- lifecycle ---------------------------------------------------------------------------------

    @classmethod
    def create(
        cls,
        location: str | Path,
        schema: Schema = TRIPS_SCHEMA,
        partition_source: str = "started_at",
        partition_name: str = "started_date",
        properties: dict[str, str] | None = None,
        **kwargs,
    ) -> Table:
        """Create an empty table at ``location``."""
        table = cls(location, **kwargs)
        if table._metadata_dir.exists() and any(table._metadata_dir.glob("v*.metadata.json")):
            raise TableExistsError(f"a table already exists at {table.location}")
        table._metadata_dir.mkdir(parents=True, exist_ok=True)
        (table.location / "data").mkdir(exist_ok=True)
        source = schema.by_name(partition_source)
        now = table.clock()
        meta = TableMetadata(
            version=1,
            table_uuid=str(uuid.uuid4()),
            location=str(table.location),
            partition_spec=PartitionSpec(source.id, partition_name),
            schemas=(schema,),
            current_schema_id=schema.schema_id,
            last_updated_ms=now,
            properties=dict(properties or {}),
        )
        if not table._publish(meta):
            raise TableExistsError(f"a table already exists at {table.location}")
        return table

    @classmethod
    def load(cls, location: str | Path, **kwargs) -> Table:
        table = cls(location, **kwargs)
        table.refresh()
        return table

    @property
    def _metadata_dir(self) -> Path:
        return self.location / "metadata"

    def _versions(self) -> list[int]:
        return sorted(int(p.name[1:6]) for p in self._metadata_dir.glob("v*.metadata.json"))

    def refresh(self) -> TableMetadata:
        """Load the latest committed metadata version."""
        versions = self._versions() if self._metadata_dir.exists() else []
        if not versions:
            raise TableNotFoundError(f"no table at {self.location}")
        path = self._metadata_dir / f"v{versions[-1]:05d}.metadata.json"
        self._metadata = TableMetadata.from_json(path.read_text(encoding="utf-8"))
        return self._metadata

    @property
    def metadata(self) -> TableMetadata:
        return self._metadata or self.refresh()

    @property
    def schema(self) -> Schema:
        return self.metadata.schema

    # --- commit protocol ------------------------------------------------------------------------

    def _publish(self, meta: TableMetadata) -> bool:
        """Atomically create ``v<version>.metadata.json``; False if that version already exists.

        The document is written to a temporary file and hard-linked into place.
        ``link`` fails if the target exists, so exactly one writer can create each
        version and readers never see a half-written file.
        """
        target = self._metadata_dir / f"v{meta.version:05d}.metadata.json"
        tmp = self._metadata_dir / f".tmp-{uuid.uuid4().hex}.json"
        tmp.write_text(meta.to_json(), encoding="utf-8")
        try:
            os.link(tmp, target)
        except FileExistsError:
            return False
        finally:
            tmp.unlink(missing_ok=True)
        self._metadata = meta
        return True

    def _timestamp(self, base: TableMetadata) -> int:
        # Strictly increasing, so the snapshot log is ordered even if the wall clock is not.
        return max(self.clock(), base.last_updated_ms + 1)

    def _backoff(self, attempt: int) -> None:
        self.commit_retries += 1
        time.sleep(random.uniform(0, 0.002 * (attempt + 1)))

    def commit_metadata(self, change: Callable[[TableMetadata], TableMetadata]) -> TableMetadata:
        """Commit a metadata-only change (schema, rollback, expiry) with retries."""
        for attempt in range(self.max_commit_retries):
            base = self.refresh()
            new = change(base)
            if self._publish(new):
                return new
            self._backoff(attempt)
        raise CommitRetriesExhaustedError(f"gave up after {self.max_commit_retries} attempts")

    def commit_files(self, operation: str, added: list[DataFile], resolve: Resolver) -> Snapshot:
        """Commit a new snapshot = (live files - removed) + added.

        On conflict or exhausted retries, the files written for this operation are
        deleted so they do not become orphans.
        """
        try:
            for attempt in range(self.max_commit_retries):
                base = self.refresh()
                current = self.live_files(base)
                removed = resolve(base, current)
                removed_paths = {f.path for f in removed}
                files = [f for f in current if f.path not in removed_paths] + list(added)

                snapshot_id = base.next_snapshot_id
                manifest = f"metadata/snap-{snapshot_id:05d}-{uuid.uuid4().hex[:8]}.manifest.json"
                (self.location / manifest).write_text(manifest_to_json(files), encoding="utf-8")
                ts = self._timestamp(base)
                snapshot = Snapshot(
                    snapshot_id=snapshot_id,
                    parent_id=base.current_snapshot_id,
                    timestamp_ms=ts,
                    operation=operation,
                    schema_id=base.current_schema_id,
                    manifest=manifest,
                    summary={
                        "added_files": len(added),
                        "removed_files": len(removed),
                        "added_records": sum(f.record_count for f in added),
                        "removed_records": sum(f.record_count for f in removed),
                        "total_files": len(files),
                        "total_records": sum(f.record_count for f in files),
                    },
                )
                new = base.evolve(
                    snapshots=(*base.snapshots, snapshot),
                    current_snapshot_id=snapshot_id,
                    snapshot_log=(*base.snapshot_log, (ts, snapshot_id)),
                    last_updated_ms=ts,
                )
                if self._publish(new):
                    return snapshot
                (self.location / manifest).unlink(missing_ok=True)
                self._backoff(attempt)
            raise CommitRetriesExhaustedError(f"gave up after {self.max_commit_retries} attempts")
        except (CommitConflictError, CommitRetriesExhaustedError):
            self.delete_files(f.path for f in added)
            raise

    # --- files ----------------------------------------------------------------------------------

    def read_manifest(self, snapshot: Snapshot) -> list[DataFile]:
        return manifest_from_json((self.location / snapshot.manifest).read_text(encoding="utf-8"))

    def live_files(self, meta: TableMetadata | None = None, snapshot_id: int | None = None) -> list[DataFile]:
        """Data files of a snapshot (default: the current one)."""
        meta = meta or self.metadata
        sid = meta.current_snapshot_id if snapshot_id is None else snapshot_id
        if sid is None:
            return []
        snapshot = meta.snapshot(sid)
        if snapshot is None:
            raise SnapshotNotFoundError(f"snapshot {sid} does not exist (it may have been expired)")
        return self.read_manifest(snapshot)

    def delete_files(self, paths: Iterable[str]) -> int:
        count = 0
        for p in paths:
            target = self.location / p
            if target.exists():
                target.unlink()
                count += 1
        return count

    def write_data_files(self, data: pa.Table, meta: TableMetadata | None = None) -> list[DataFile]:
        """Validate ``data`` against the current schema and write it as partitioned, sorted files."""
        meta = meta or self.metadata
        schema = meta.schema
        data = schema.conform(data)
        if data.num_rows == 0:
            return []
        spec = meta.partition_spec
        source = schema.by_id(spec.source_field_id)
        assert source is not None
        days = pc.cast(pc.cast(data[source.name], pa.date32()), pa.string())
        written: list[DataFile] = []
        for day in sorted(set(days.to_pylist())):
            part = data.filter(pc.equal(days, day)).sort_by(source.name)
            for start in range(0, part.num_rows, self.target_file_rows):
                chunk = part.slice(start, self.target_file_rows)
                rel = f"data/{spec.name}={day}/{uuid.uuid4().hex}.parquet"
                path = self.location / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                pq.write_table(chunk, path, compression="zstd")
                written.append(
                    DataFile(
                        path=rel,
                        partition=day,
                        record_count=chunk.num_rows,
                        file_size_bytes=path.stat().st_size,
                        schema_id=schema.schema_id,
                        column_stats=column_stats(chunk, schema),
                    )
                )
        return written

    def read_data_file(self, data_file: DataFile, read_schema: Schema, meta: TableMetadata) -> pa.Table:
        """Read one file and project it onto ``read_schema`` by field id (handles renames and adds)."""
        file_schema = meta.schema_by_id(data_file.schema_id)
        raw = pq.read_table(self.location / data_file.path)
        columns = []
        for f in read_schema.fields:
            old = file_schema.by_id(f.id)
            if old is not None and old.name in raw.column_names:
                columns.append(raw[old.name].cast(f.arrow_type))
            else:
                columns.append(pa.nulls(raw.num_rows, f.arrow_type))
        return pa.Table.from_arrays(columns, schema=read_schema.to_arrow())

    # --- writes -----------------------------------------------------------------------------------

    def prepare_append(self, data: pa.Table) -> PendingCommit:
        added = self.write_data_files(data, self.refresh())
        # Appends never conflict: they remove nothing and depend on nothing.
        return PendingCommit(self, "append", added, lambda _meta, _files: [])

    def append(self, data: pa.Table) -> Snapshot:
        """Add rows. Safe to run concurrently with any other operation."""
        return self.prepare_append(data).commit()

    def prepare_overwrite_partitions(self, data: pa.Table) -> PendingCommit:
        start = self.refresh()
        added = self.write_data_files(data, start)
        partitions = {f.partition for f in added}
        expected = {f.path for f in self.live_files(start) if f.partition in partitions}

        def resolve(_meta: TableMetadata, current: list[DataFile]) -> list[DataFile]:
            in_scope = [f for f in current if f.partition in partitions]
            if {f.path for f in in_scope} != expected:
                raise CommitConflictError(
                    f"partitions {sorted(partitions)} changed since the overwrite was planned"
                )
            return in_scope

        return PendingCommit(self, "overwrite", added, resolve, {"partitions": len(partitions)})

    def overwrite_partitions(self, data: pa.Table) -> Snapshot:
        """Replace every partition that ``data`` touches (an idempotent backfill / re-delivery)."""
        return self.prepare_overwrite_partitions(data).commit()

    def prepare_delete(self, where: Filter | str) -> PendingCommit | None:
        """Plan a copy-on-write delete. Returns ``None`` if no row matches."""
        where = Filter.parse(where) if isinstance(where, str) else where
        start = self.refresh()
        schema = start.schema
        bound = where.bind(schema)
        start_files = self.live_files(start)
        spec = start.partition_spec
        removed: list[DataFile] = []
        added: list[DataFile] = []
        deleted_rows = 0
        for f in start_files:
            if not (bound.might_match_partition(spec.source_field_id, f.partition)):
                continue
            if not bound.might_match_stats(f.column_stats):
                continue
            rows = self.read_data_file(f, schema, start)
            mask = bound.mask(rows)
            hits = rows.num_rows if mask is None else (pc.sum(mask).as_py() or 0)
            if hits == 0:
                continue
            removed.append(f)
            deleted_rows += hits
            keep = rows.filter(pc.invert(mask)) if mask is not None else rows.slice(0, 0)
            added.extend(self.write_data_files(keep, start))
        if not removed:
            return None
        start_paths = {f.path for f in start_files}

        def resolve(_meta: TableMetadata, current: list[DataFile]) -> list[DataFile]:
            live = {f.path for f in current}
            gone = [f.path for f in removed if f.path not in live]
            if gone:
                raise CommitConflictError(f"{len(gone)} file(s) to rewrite were replaced by another commit")
            new = [f for f in current if f.path not in start_paths]
            if any(
                bound.might_match_partition(spec.source_field_id, f.partition)
                and bound.might_match_stats(f.column_stats)
                for f in new
            ):
                raise CommitConflictError("rows that may match the delete were added by another commit")
            return removed

        return PendingCommit(self, "delete", added, resolve, {"deleted_records": deleted_rows})

    def delete_where(self, where: Filter | str) -> tuple[Snapshot | None, int]:
        """Delete matching rows. Returns the new snapshot (or None) and the number of rows deleted."""
        pending = self.prepare_delete(where)
        if pending is None:
            return None, 0
        return pending.commit(), pending.details["deleted_records"]

    # --- schema evolution ------------------------------------------------------------------------

    def _evolve_schema(self, change: Callable[[Schema], Schema]) -> Schema:
        def apply(base: TableMetadata) -> TableMetadata:
            new_schema = change(base.schema)
            new_schema = Schema(max(s.schema_id for s in base.schemas) + 1, new_schema.fields)
            return base.evolve(
                schemas=(*base.schemas, new_schema),
                current_schema_id=new_schema.schema_id,
                last_updated_ms=self._timestamp(base),
            )

        return self.commit_metadata(apply).schema

    def add_column(self, name: str, type_: str, doc: str = "") -> Schema:
        """Add an optional column. Metadata-only: no data file is rewritten."""
        return self._evolve_schema(lambda s: s.add_column(name, type_, doc))

    def rename_column(self, old: str, new: str) -> Schema:
        """Rename a column. Metadata-only: files keep the old name and are mapped by field id."""
        return self._evolve_schema(lambda s: s.rename_column(old, new))

    # --- reads and history -------------------------------------------------------------------------

    def snapshot_as_of(self, timestamp_ms: int) -> Snapshot:
        """The snapshot that was current at ``timestamp_ms``."""
        meta = self.refresh()
        candidates = [sid for ts, sid in meta.snapshot_log if ts <= timestamp_ms]
        if not candidates or meta.snapshot(candidates[-1]) is None:
            raise SnapshotNotFoundError(f"no retained snapshot was current at {timestamp_ms}")
        snapshot = meta.snapshot(candidates[-1])
        assert snapshot is not None
        return snapshot

    def scan(
        self,
        where: Filter | str | None = None,
        *,
        snapshot_id: int | None = None,
        as_of_ms: int | None = None,
        columns: list[str] | None = None,
    ) -> ScanPlan:
        """Plan a read of the current snapshot, or of an older one (time travel)."""
        meta = self.refresh()
        if as_of_ms is not None:
            snapshot_id = self.snapshot_as_of(as_of_ms).snapshot_id
        if snapshot_id is not None and snapshot_id != meta.current_snapshot_id:
            snapshot = meta.snapshot(snapshot_id)
            if snapshot is None:
                raise SnapshotNotFoundError(f"snapshot {snapshot_id} does not exist")
            schema = meta.schema_by_id(snapshot.schema_id)  # read history as it looked then
        else:
            snapshot = meta.current_snapshot
            schema = meta.schema
        where = Filter.parse(where) if isinstance(where, str) or where is None else where
        bound = where.bind(schema)
        files = self.live_files(meta, snapshot.snapshot_id) if snapshot else []
        spec = meta.partition_spec
        after_partition = [f for f in files if bound.might_match_partition(spec.source_field_id, f.partition)]
        after_stats = [f for f in after_partition if bound.might_match_stats(f.column_stats)]
        return ScanPlan(
            table=self,
            metadata=meta,
            snapshot=snapshot,
            schema=schema,
            filter=bound,
            files=after_stats,
            total_files=len(files),
            pruned_by_partition=len(files) - len(after_partition),
            pruned_by_stats=len(after_partition) - len(after_stats),
            columns=columns,
        )

    def read(self, where: Filter | str | None = None, **kwargs) -> pa.Table:
        """Shortcut for ``scan(...).to_arrow()``."""
        return self.scan(where, **kwargs).to_arrow()

    def history(self) -> list[dict]:
        """One row per change of the current snapshot, oldest first."""
        meta = self.refresh()
        rows = []
        for ts, sid in meta.snapshot_log:
            snap = meta.snapshot(sid)
            if snap is None:
                continue
            rows.append(
                {
                    "timestamp_ms": ts,
                    "snapshot_id": sid,
                    "parent_id": snap.parent_id,
                    "operation": snap.operation if snap.timestamp_ms == ts else "rollback",
                    "is_current": sid == meta.current_snapshot_id,
                    **snap.summary,
                }
            )
        return rows

    def rollback_to(self, snapshot_id: int) -> Snapshot:
        """Make an older snapshot current again. Metadata-only; later snapshots stay in history."""

        def apply(base: TableMetadata) -> TableMetadata:
            if base.snapshot(snapshot_id) is None:
                raise SnapshotNotFoundError(f"snapshot {snapshot_id} does not exist")
            ts = self._timestamp(base)
            return base.evolve(
                current_snapshot_id=snapshot_id,
                snapshot_log=(*base.snapshot_log, (ts, snapshot_id)),
                last_updated_ms=ts,
            )

        self.commit_metadata(apply)
        snap = self.metadata.snapshot(snapshot_id)
        assert snap is not None
        return snap

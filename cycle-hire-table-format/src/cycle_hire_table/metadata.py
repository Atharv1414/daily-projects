"""Immutable table metadata: data files, snapshots and the metadata document.

Layout on disk::

    <table>/
      data/started_date=2026-11-03/<uuid>.parquet    immutable data files
      metadata/
        v00001.metadata.json                         one file per committed version
        snap-00003-<uuid>.manifest.json              data files of snapshot 3

A commit never edits a file. It writes a new manifest and a new
``vNNNNN.metadata.json``; whoever creates version N+1 first wins. The current
table state is simply the highest version number.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace

from .schema import Schema


@dataclass(frozen=True)
class PartitionSpec:
    """Identity of the partition column: ``name = day(source column)``."""

    source_field_id: int
    name: str
    transform: str = "day"

    def to_dict(self) -> dict:
        return {"source_field_id": self.source_field_id, "name": self.name, "transform": self.transform}

    @classmethod
    def from_dict(cls, data: dict) -> PartitionSpec:
        return cls(data["source_field_id"], data["name"], data.get("transform", "day"))


@dataclass(frozen=True)
class DataFile:
    """One immutable Parquet file and the statistics used to prune it."""

    path: str
    partition: str
    record_count: int
    file_size_bytes: int
    schema_id: int
    column_stats: dict[str, dict] = field(default_factory=dict, hash=False, compare=False)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "partition": self.partition,
            "record_count": self.record_count,
            "file_size_bytes": self.file_size_bytes,
            "schema_id": self.schema_id,
            "column_stats": self.column_stats,
        }

    @classmethod
    def from_dict(cls, data: dict) -> DataFile:
        return cls(
            data["path"],
            data["partition"],
            data["record_count"],
            data["file_size_bytes"],
            data["schema_id"],
            data.get("column_stats", {}),
        )


@dataclass(frozen=True)
class Snapshot:
    """The complete set of data files at one point in the table's history."""

    snapshot_id: int
    parent_id: int | None
    timestamp_ms: int
    operation: str
    schema_id: int
    manifest: str
    summary: dict[str, int] = field(default_factory=dict, hash=False, compare=False)

    def to_dict(self) -> dict:
        return {
            "snapshot_id": self.snapshot_id,
            "parent_id": self.parent_id,
            "timestamp_ms": self.timestamp_ms,
            "operation": self.operation,
            "schema_id": self.schema_id,
            "manifest": self.manifest,
            "summary": self.summary,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Snapshot:
        return cls(
            data["snapshot_id"],
            data["parent_id"],
            data["timestamp_ms"],
            data["operation"],
            data["schema_id"],
            data["manifest"],
            data.get("summary", {}),
        )


@dataclass(frozen=True)
class TableMetadata:
    """Everything a reader needs, as of one committed version."""

    version: int
    table_uuid: str
    location: str
    partition_spec: PartitionSpec
    schemas: tuple[Schema, ...]
    current_schema_id: int
    snapshots: tuple[Snapshot, ...] = ()
    current_snapshot_id: int | None = None
    snapshot_log: tuple[tuple[int, int], ...] = ()
    """``(timestamp_ms, snapshot_id)`` each time the current snapshot changed; used for time travel."""
    last_updated_ms: int = 0
    properties: dict[str, str] = field(default_factory=dict, hash=False, compare=False)

    @property
    def schema(self) -> Schema:
        return self.schema_by_id(self.current_schema_id)

    def schema_by_id(self, schema_id: int) -> Schema:
        for s in self.schemas:
            if s.schema_id == schema_id:
                return s
        raise KeyError(f"schema {schema_id} not found")

    @property
    def current_snapshot(self) -> Snapshot | None:
        return self.snapshot(self.current_snapshot_id) if self.current_snapshot_id is not None else None

    def snapshot(self, snapshot_id: int) -> Snapshot | None:
        for s in self.snapshots:
            if s.snapshot_id == snapshot_id:
                return s
        return None

    @property
    def next_snapshot_id(self) -> int:
        return max((s.snapshot_id for s in self.snapshots), default=0) + 1

    def evolve(self, **changes: object) -> TableMetadata:
        """Copy with changes and the version number incremented."""
        return replace(self, version=self.version + 1, **changes)  # type: ignore[arg-type]

    def to_json(self) -> str:
        doc = {
            "format_version": 1,
            "version": self.version,
            "table_uuid": self.table_uuid,
            "location": self.location,
            "partition_spec": self.partition_spec.to_dict(),
            "current_schema_id": self.current_schema_id,
            "schemas": [s.to_dict() for s in self.schemas],
            "current_snapshot_id": self.current_snapshot_id,
            "snapshots": [s.to_dict() for s in self.snapshots],
            "snapshot_log": [{"timestamp_ms": t, "snapshot_id": i} for t, i in self.snapshot_log],
            "last_updated_ms": self.last_updated_ms,
            "properties": self.properties,
        }
        return json.dumps(doc, indent=2) + "\n"

    @classmethod
    def from_json(cls, text: str) -> TableMetadata:
        doc = json.loads(text)
        return cls(
            version=doc["version"],
            table_uuid=doc["table_uuid"],
            location=doc["location"],
            partition_spec=PartitionSpec.from_dict(doc["partition_spec"]),
            schemas=tuple(Schema.from_dict(s) for s in doc["schemas"]),
            current_schema_id=doc["current_schema_id"],
            snapshots=tuple(Snapshot.from_dict(s) for s in doc["snapshots"]),
            current_snapshot_id=doc["current_snapshot_id"],
            snapshot_log=tuple((e["timestamp_ms"], e["snapshot_id"]) for e in doc["snapshot_log"]),
            last_updated_ms=doc["last_updated_ms"],
            properties=doc.get("properties", {}),
        )


def manifest_to_json(files: list[DataFile]) -> str:
    return json.dumps({"data_files": [f.to_dict() for f in files]}, indent=1) + "\n"


def manifest_from_json(text: str) -> list[DataFile]:
    return [DataFile.from_dict(d) for d in json.loads(text)["data_files"]]

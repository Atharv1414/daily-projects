"""Cycle Hire Table Format: an ACID table format on Parquet for cycle-hire trip data.

Snapshot isolation with optimistic-concurrency commits, time travel, schema
evolution by field id, partition and min/max pruning, copy-on-write deletes,
compaction and snapshot expiry, in the style of Apache Iceberg.
"""

from .errors import CommitConflictError, SchemaError, SnapshotNotFoundError, TableError
from .expressions import Filter, Predicate
from .schema import TRIPS_SCHEMA, Field, Schema
from .table import ScanPlan, Table

__version__ = "1.0.0"

__all__ = [
    "TRIPS_SCHEMA",
    "CommitConflictError",
    "Field",
    "Filter",
    "Predicate",
    "ScanPlan",
    "Schema",
    "SchemaError",
    "SnapshotNotFoundError",
    "Table",
    "TableError",
    "__version__",
]

"""The data contract for depot ticket exports, and schema-drift detection against it."""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

ALLOWED_TICKET_TYPES = frozenset({"single", "return", "day", "weekly"})
ALLOWED_PAYMENTS = frozenset({"contactless", "cash", "mobile", "smartcard"})
TYPE_THRESHOLD = 0.95


@dataclass(frozen=True)
class ColumnSpec:
    """One contracted column: its logical type and whether it may be empty."""

    name: str
    dtype: str  # "string" | "integer" | "timestamp"
    nullable: bool = False


CONTRACT: tuple[ColumnSpec, ...] = (
    ColumnSpec("ticket_id", "string"),
    ColumnSpec("sold_at", "timestamp"),
    ColumnSpec("depot", "string"),
    ColumnSpec("route_id", "string"),
    ColumnSpec("board_stop", "string"),
    ColumnSpec("alight_stop", "string"),
    ColumnSpec("ticket_type", "string"),
    ColumnSpec("fare_pence", "integer"),
    ColumnSpec("payment_method", "string"),
)
CONTRACT_COLUMNS = [c.name for c in CONTRACT]


@dataclass(frozen=True)
class SchemaChange:
    change_type: str  # added | removed | type_changed
    column: str
    detail: str
    is_breaking: bool


@dataclass
class DriftReport:
    """Differences between a file's columns and the contract."""

    changes: list[SchemaChange] = field(default_factory=list)

    @property
    def is_breaking(self) -> bool:
        return any(c.is_breaking for c in self.changes)

    @property
    def added(self) -> list[str]:
        return [c.column for c in self.changes if c.change_type == "added"]


def infer_type(values: pd.Series) -> str:
    """Infer the logical type of a raw string column from its non-empty values."""
    sample = values.dropna().astype(str)
    sample = sample[sample != ""]
    if sample.empty:
        return "string"
    # A type is accepted when 95% of values fit it, so a few bad rows are left to
    # row validation instead of quarantining the whole file.
    if sample.str.fullmatch(r"-?\d+").mean() >= TYPE_THRESHOLD:
        return "integer"
    if sample.str.fullmatch(r"-?\d+\.\d+").mean() >= TYPE_THRESHOLD:
        return "decimal"
    if pd.to_datetime(sample, errors="coerce", format="ISO8601").notna().mean() >= TYPE_THRESHOLD:
        return "timestamp"
    return "string"


def detect_drift(frame: pd.DataFrame) -> DriftReport:
    """Compare a raw (all-string) frame with the contract.

    Extra columns are additive and safe: they are recorded and ignored. A missing
    contracted column or a column whose type changed is breaking: the file must be
    quarantined rather than loaded with silently wrong values.
    """
    report = DriftReport()
    present = set(frame.columns)
    for spec in CONTRACT:
        if spec.name not in present:
            report.changes.append(SchemaChange("removed", spec.name, "contracted column missing", True))
            continue
        found = infer_type(frame[spec.name])
        if spec.dtype != "string" and found != spec.dtype:
            report.changes.append(
                SchemaChange("type_changed", spec.name, f"expected {spec.dtype}, found {found}", True)
            )
    for name in frame.columns:
        if name not in CONTRACT_COLUMNS:
            found = infer_type(frame[name])
            report.changes.append(SchemaChange("added", name, f"new {found} column", False))
    return report

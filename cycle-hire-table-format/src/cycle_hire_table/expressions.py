"""Row filters, and the pruning logic that uses them to skip files.

A filter is a conjunction (AND) of simple ``column <op> value`` predicates. The
same filter is used three ways:

1. **Partition pruning**: a predicate on the partition source column rules out
   whole day partitions without opening any file.
2. **File pruning**: per-file min/max statistics rule out files whose value
   range cannot satisfy a predicate.
3. **Row filtering**: the surviving files are read and the filter is applied
   exactly with Arrow compute.

Pruning is conservative: it may keep a file that has no matching rows, but it
must never skip a file that has one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone

import pyarrow as pa
import pyarrow.compute as pc

from .errors import SchemaError
from .schema import Field, Schema

OPERATORS = ("=", "!=", "<", "<=", ">", ">=")
_ARROW_OPS = {
    "=": pc.equal,
    "!=": pc.not_equal,
    "<": pc.less,
    "<=": pc.less_equal,
    ">": pc.greater,
    ">=": pc.greater_equal,
}
_PREDICATE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*(!=|<=|>=|=|<|>)\s*(.+?)\s*$")


def to_micros(value: datetime | date | str | int) -> int:
    """Convert a timestamp-like value to microseconds since the Unix epoch (UTC)."""
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    delta = value - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def micros_to_day(micros: int) -> str:
    """Day partition value (``YYYY-MM-DD``) for a timestamp in microseconds."""
    return datetime.fromtimestamp(micros / 1_000_000, tz=timezone.utc).strftime("%Y-%m-%d")


def coerce(field: Field, value: object) -> object:
    """Convert a user-supplied value to the form used in statistics for ``field``."""
    if value is None:
        raise SchemaError("comparisons with null are not supported; use a specific value")
    try:
        if field.type == "timestamp":
            return to_micros(value)  # type: ignore[arg-type]
        if field.type == "long":
            return int(value)  # type: ignore[call-overload]
        if field.type == "double":
            return float(value)  # type: ignore[arg-type]
        if field.type == "boolean":
            return value if isinstance(value, bool) else str(value).lower() in {"true", "1", "yes"}
    except (TypeError, ValueError) as exc:
        raise SchemaError(f"value {value!r} is not a valid {field.type} for {field.name!r}") from exc
    return str(value)


@dataclass(frozen=True)
class Predicate:
    """``column <op> value``."""

    column: str
    op: str
    value: object

    def __post_init__(self) -> None:
        if self.op not in OPERATORS:
            raise SchemaError(f"unsupported operator {self.op!r}; use one of {', '.join(OPERATORS)}")

    def __str__(self) -> str:
        return f"{self.column} {self.op} {self.value}"

    def might_match_range(self, low: object, high: object) -> bool:
        """Could any value in ``[low, high]`` satisfy this predicate? (Values already coerced.)"""
        v = self.value
        if low is None or high is None:  # all-null column: no comparison can be true
            return False
        match self.op:
            case "=":
                return low <= v <= high  # type: ignore[operator]
            case "!=":
                return not (low == high == v)
            case "<":
                return low < v  # type: ignore[operator]
            case "<=":
                return low <= v  # type: ignore[operator]
            case ">":
                return high > v  # type: ignore[operator]
            case _:  # ">="
                return high >= v  # type: ignore[operator]


@dataclass(frozen=True)
class Filter:
    """A conjunction of predicates. An empty filter matches every row."""

    predicates: tuple[Predicate, ...] = ()

    def __str__(self) -> str:
        return " AND ".join(str(p) for p in self.predicates) or "TRUE"

    @classmethod
    def parse(cls, text: str | None) -> Filter:
        """Parse ``"col >= value AND col2 = value2"``. Quotes around values are optional."""
        if not text or not text.strip():
            return cls()
        predicates = []
        for part in re.split(r"\s+AND\s+", text.strip(), flags=re.IGNORECASE):
            m = _PREDICATE_RE.match(part)
            if not m:
                raise SchemaError(f"cannot parse predicate {part!r}; expected 'column <op> value'")
            column, op, value = m.groups()
            predicates.append(Predicate(column, op, value.strip("'\"")))
        return cls(tuple(predicates))

    def bind(self, schema: Schema) -> BoundFilter:
        """Resolve column names to field ids and coerce values to the column types."""
        bound = []
        for p in self.predicates:
            f = schema.by_name(p.column)
            bound.append((f, Predicate(p.column, p.op, coerce(f, p.value))))
        return BoundFilter(tuple(bound))


@dataclass(frozen=True)
class BoundFilter:
    """A filter resolved against one schema: each predicate is paired with its field."""

    terms: tuple[tuple[Field, Predicate], ...]

    @property
    def is_empty(self) -> bool:
        return not self.terms

    def might_match_partition(self, source_field_id: int, day: str) -> bool:
        """Can a day partition hold matching rows? Only predicates on the source column count."""
        for f, p in self.terms:
            if f.id != source_field_id:
                continue
            target = micros_to_day(p.value)  # type: ignore[arg-type]
            # Truncating to a day loses precision, so strict comparisons become inclusive.
            ok = {
                "=": day == target,
                "!=": True,
                "<": day <= target,
                "<=": day <= target,
                ">": day >= target,
                ">=": day >= target,
            }[p.op]
            if not ok:
                return False
        return True

    def might_match_stats(self, stats: dict[str, dict]) -> bool:
        """Can a file with these per-field min/max statistics hold matching rows?"""
        for f, p in self.terms:
            s = stats.get(str(f.id))
            if s is None:  # column did not exist when the file was written: every value is null
                return False
            if not p.might_match_range(s["min"], s["max"]):
                return False
        return True

    def mask(self, table: pa.Table) -> pa.ChunkedArray | None:
        """Exact boolean row mask for a table in this filter's schema (``None`` = keep all)."""
        result = None
        for f, p in self.terms:
            value = (
                pa.scalar(p.value, type=pa.int64()).cast(f.arrow_type) if f.type == "timestamp" else p.value
            )
            term = pc.fill_null(_ARROW_OPS[p.op](table[f.name], value), False)
            result = term if result is None else pc.and_(result, term)
        return result

"""Table schemas with stable field ids.

Every column has a numeric id that never changes. Data files remember the schema
they were written with, so a reader matches columns by id rather than by name.
That is what makes a rename a metadata-only change: old Parquet files keep the
old column name, and the reader maps it to the new one through the id.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pyarrow as pa

from .errors import SchemaError

ARROW_TYPES: dict[str, pa.DataType] = {
    "string": pa.string(),
    "long": pa.int64(),
    "double": pa.float64(),
    "boolean": pa.bool_(),
    "timestamp": pa.timestamp("us"),
}


@dataclass(frozen=True)
class Field:
    """One column: a stable id, a name, a logical type and nullability."""

    id: int
    name: str
    type: str
    required: bool = False
    doc: str = ""

    def __post_init__(self) -> None:
        if self.type not in ARROW_TYPES:
            raise SchemaError(f"unsupported type {self.type!r} for field {self.name!r}")

    @property
    def arrow_type(self) -> pa.DataType:
        return ARROW_TYPES[self.type]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "required": self.required,
            "doc": self.doc,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Field:
        return cls(data["id"], data["name"], data["type"], data.get("required", False), data.get("doc", ""))


@dataclass(frozen=True)
class Schema:
    """An ordered set of fields with a schema id."""

    schema_id: int
    fields: tuple[Field, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        names = [f.name for f in self.fields]
        ids = [f.id for f in self.fields]
        if len(set(names)) != len(names):
            raise SchemaError(f"duplicate column names in schema {self.schema_id}")
        if len(set(ids)) != len(ids):
            raise SchemaError(f"duplicate field ids in schema {self.schema_id}")

    @property
    def names(self) -> list[str]:
        return [f.name for f in self.fields]

    @property
    def highest_field_id(self) -> int:
        return max((f.id for f in self.fields), default=0)

    def by_name(self, name: str) -> Field:
        for f in self.fields:
            if f.name == name:
                return f
        raise SchemaError(f"unknown column {name!r}; columns are {', '.join(self.names)}")

    def by_id(self, field_id: int) -> Field | None:
        for f in self.fields:
            if f.id == field_id:
                return f
        return None

    def to_arrow(self) -> pa.Schema:
        return pa.schema([pa.field(f.name, f.arrow_type, nullable=not f.required) for f in self.fields])

    def to_dict(self) -> dict:
        return {"schema_id": self.schema_id, "fields": [f.to_dict() for f in self.fields]}

    @classmethod
    def from_dict(cls, data: dict) -> Schema:
        return cls(data["schema_id"], tuple(Field.from_dict(f) for f in data["fields"]))

    # --- evolution -------------------------------------------------------------------------------

    def add_column(self, name: str, type_: str, doc: str = "") -> Schema:
        """Return a new schema with an optional column appended.

        New columns must be optional: files written before the change have no
        values for them, so readers fill them with nulls.
        """
        if name in self.names:
            raise SchemaError(f"column {name!r} already exists")
        new_field = Field(self.highest_field_id + 1, name, type_, required=False, doc=doc)
        return Schema(self.schema_id + 1, (*self.fields, new_field))

    def rename_column(self, old: str, new: str) -> Schema:
        """Return a new schema where ``old`` is called ``new``; the field id is kept."""
        target = self.by_name(old)
        if new in self.names:
            raise SchemaError(f"column {new!r} already exists")
        fields = tuple(
            Field(f.id, new, f.type, f.required, f.doc) if f.id == target.id else f for f in self.fields
        )
        return Schema(self.schema_id + 1, fields)

    def conform(self, table: pa.Table) -> pa.Table:
        """Cast incoming data to this schema, or raise :class:`SchemaError`.

        Unknown columns and nulls in required columns are rejected rather than
        silently dropped; missing optional columns are filled with nulls.
        """
        unknown = sorted(set(table.column_names) - set(self.names))
        if unknown:
            raise SchemaError(f"columns not in table schema: {', '.join(unknown)}")
        columns = []
        for f in self.fields:
            if f.name in table.column_names:
                column = table[f.name]
                try:
                    column = column.cast(f.arrow_type)
                except (pa.ArrowInvalid, pa.ArrowNotImplementedError) as exc:
                    raise SchemaError(f"column {f.name!r} cannot be cast to {f.type}: {exc}") from exc
            elif f.required:
                raise SchemaError(f"required column {f.name!r} is missing")
            else:
                column = pa.nulls(table.num_rows, f.arrow_type)
            if f.required and column.null_count:
                raise SchemaError(f"required column {f.name!r} has {column.null_count} null value(s)")
            columns.append(column)
        return pa.Table.from_arrays(columns, schema=self.to_arrow())


TRIPS_SCHEMA = Schema(
    0,
    (
        Field(1, "trip_id", "string", True, "Unique trip reference"),
        Field(2, "bike_id", "string", True, "Bike fleet number"),
        Field(3, "member_id", "string", False, "Member account; null for pay-as-you-go riders"),
        Field(4, "start_station", "string", True, "Docking station where the trip started"),
        Field(5, "end_station", "string", True, "Docking station where the trip ended"),
        Field(6, "started_at", "timestamp", True, "Undock time, UTC"),
        Field(7, "ended_at", "timestamp", True, "Dock time, UTC"),
        Field(8, "duration_s", "long", True, "Trip length in seconds"),
        Field(9, "fare_gbp", "double", True, "Fare charged in pounds"),
    ),
)
"""Initial schema of the cycle-hire ``trips`` table."""

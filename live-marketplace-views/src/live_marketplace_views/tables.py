"""Source tables: what an event may look like, and how events become changes of a table."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from live_marketplace_views.errors import InvalidEventError
from live_marketplace_views.plan import Source
from live_marketplace_views.zset import Row, Value, ZSet

MAX_INTEGER = 2**53


@dataclass(frozen=True)
class Field:
    name: str
    type: type[int] | type[str]
    nullable: bool = False
    minimum: int | None = None
    choices: tuple[str, ...] = ()

    def check(self, value: Any) -> Value:
        if value is None:
            if self.nullable:
                return None
            raise InvalidEventError(f"{self.name} is missing")
        # In Python, True is an int. In a price it is a mistake.
        if not isinstance(value, self.type) or isinstance(value, bool):
            raise InvalidEventError(f"{self.name} should be {self.type.__name__}, got {value!r}")
        if isinstance(value, int):
            if abs(value) > MAX_INTEGER:
                raise InvalidEventError(f"{self.name} is too large: {value}")
            if self.minimum is not None and value < self.minimum:
                raise InvalidEventError(f"{self.name} is below {self.minimum}: {value}")
        if self.choices and value not in self.choices:
            raise InvalidEventError(f"{self.name} is not one of {', '.join(self.choices)}")
        return value


@dataclass(frozen=True)
class TableSchema:
    name: str
    fields: tuple[Field, ...]  # the first one is the key

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(field.name for field in self.fields)

    def source(self) -> Source:
        return Source(self.name, self.columns)


@dataclass(frozen=True)
class Event:
    """The state of one row at one version, or its deletion."""

    table: str
    key: Value
    version: int
    row: Row | None


def parse_event(raw: Any, schemas: Mapping[str, TableSchema]) -> Event:
    if not isinstance(raw, dict):
        raise InvalidEventError("an event should be an object")
    schema = schemas.get(raw.get("table", ""))
    if schema is None:
        raise InvalidEventError(f"unknown table {raw.get('table')!r}")
    version = raw.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise InvalidEventError(f"version should be a whole number from 1, got {version!r}")
    values = raw.get("row")
    if not isinstance(values, dict):
        raise InvalidEventError("row should be an object")
    match raw.get("op"):
        case "delete":
            return Event(
                schema.name,
                schema.fields[0].check(values.get(schema.fields[0].name)),
                version,
                None,
            )
        case "upsert":
            unknown = values.keys() - set(schema.columns)
            if unknown:
                raise InvalidEventError(f"unknown column {', '.join(sorted(unknown))}")
            row = tuple(field.check(values.get(field.name)) for field in schema.fields)
            return Event(schema.name, row[0], version, row)
        case other:
            raise InvalidEventError(f"op should be upsert or delete, got {other!r}")


class KeyedTable:
    """The newest version of every row. Older versions that turn up late change nothing.

    A deleted row leaves its version behind, or a late update would bring it back to life.
    """

    def __init__(self) -> None:
        self._rows: dict[Value, tuple[int, Row | None]] = {}

    def apply(self, event: Event, delta: ZSet) -> bool:
        """Adds the effect of an event to ``delta``. False if the event was out of date."""
        version, current = self._rows.get(event.key, (0, None))
        if event.version <= version:
            return False
        self._rows[event.key] = (event.version, event.row)
        if current is not None:
            delta.add(current, -1)
        if event.row is not None:
            delta.add(event.row, 1)
        return True

    def contents(self) -> Iterable[Row]:
        return (row for _, row in self._rows.values() if row is not None)

    def save(self) -> list[Any]:
        return [[key, version, row] for key, (version, row) in self._rows.items()]

    def load(self, state: list[Any]) -> None:
        self._rows = {key: (v, None if row is None else tuple(row)) for key, v, row in state}

"""View definitions. A plan knows its columns and its SQL, and nothing about how it is run.

Plans are immutable and compare by content, so two views that contain the same join are seen to
contain the same join, and the engine keeps it once.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cached_property

from live_marketplace_views.errors import PlanError
from live_marketplace_views.expressions import Expression

AGGREGATES = ("count", "sum", "min", "max")


class Plan:
    @property
    def columns(self) -> tuple[str, ...]:
        raise NotImplementedError

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return ()

    def sql(self) -> str:
        raise NotImplementedError

    def label(self) -> str:
        return type(self).__name__.lower()

    def walk(self) -> Iterator[Plan]:
        yield self
        for node in self.inputs:
            yield from node.walk()

    # Builders, so that a view reads from top to bottom.

    def where(self, condition: Expression) -> Plan:
        return Filter(self, condition)

    def select(self, *names: str, **computed: Expression) -> Plan:
        from live_marketplace_views.expressions import col

        return Project(self, tuple([(n, col(n)) for n in names] + list(computed.items())))

    def join(self, other: Plan, *on: str) -> Plan:
        return Join(self, other, on, keep_unmatched=False)

    def left_join(self, other: Plan, *on: str) -> Plan:
        return Join(self, other, on, keep_unmatched=True)

    def group_by(self, *keys: str, **measures: Aggregate) -> Plan:
        return GroupBy(self, keys, tuple(measures.items()))

    def distinct(self) -> Plan:
        return Distinct(self)

    def union_all(self, other: Plan) -> Plan:
        return UnionAll(self, other)

    def top(self, limit: int, per: Sequence[str], by: Mapping[str, str]) -> Plan:
        return TopK(self, limit, tuple(per), tuple(by.items()))


@dataclass(frozen=True)
class Source(Plan):
    table: str
    names: tuple[str, ...]

    @property
    def columns(self) -> tuple[str, ...]:
        return self.names

    def sql(self) -> str:
        return f"SELECT {_list(self.names)} FROM {self.table}"

    def label(self) -> str:
        return f"source {self.table}"


@dataclass(frozen=True)
class Filter(Plan):
    source: Plan
    condition: Expression

    def __post_init__(self) -> None:
        self.condition.bind(self.source.columns)

    @property
    def columns(self) -> tuple[str, ...]:
        return self.source.columns

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.source,)

    def sql(self) -> str:
        return f"SELECT * FROM ({self.source.sql()}) WHERE {self.condition.sql()}"


@dataclass(frozen=True)
class Project(Plan):
    source: Plan
    outputs: tuple[tuple[str, Expression], ...]

    def __post_init__(self) -> None:
        _check_unique(self.columns)
        for _, expression in self.outputs:
            expression.bind(self.source.columns)

    @cached_property
    def columns(self) -> tuple[str, ...]:  # type: ignore[override]
        return tuple(name for name, _ in self.outputs)

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.source,)

    def sql(self) -> str:
        outputs = ", ".join(f'{expression.sql()} AS "{name}"' for name, expression in self.outputs)
        return f"SELECT {outputs} FROM ({self.source.sql()})"


@dataclass(frozen=True)
class Join(Plan):
    """Joins on columns of the same name, which appear once in the result. NULL matches nothing."""

    left: Plan
    right: Plan
    on: tuple[str, ...]
    keep_unmatched: bool

    def __post_init__(self) -> None:
        if not self.on:
            raise PlanError("a join needs at least one column")
        for side in (self.left, self.right):
            _check_known(self.on, side.columns)
        _check_unique(self.columns)

    @cached_property
    def right_only(self) -> tuple[str, ...]:
        return tuple(c for c in self.right.columns if c not in self.on)

    @cached_property
    def columns(self) -> tuple[str, ...]:  # type: ignore[override]
        return self.left.columns + self.right_only

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.left, self.right)

    def sql(self) -> str:
        kind = "LEFT JOIN" if self.keep_unmatched else "JOIN"
        outputs = [f'l."{c}"' for c in self.left.columns] + [f'r."{c}"' for c in self.right_only]
        condition = " AND ".join(f'l."{c}" = r."{c}"' for c in self.on)
        return (
            f"SELECT {', '.join(outputs)} FROM ({self.left.sql()}) AS l "
            f"{kind} ({self.right.sql()}) AS r ON {condition}"
        )

    def label(self) -> str:
        return f"{'left join' if self.keep_unmatched else 'join'} on {', '.join(self.on)}"


@dataclass(frozen=True)
class Aggregate:
    function: str
    column: str | None = None

    def __post_init__(self) -> None:
        if self.function not in AGGREGATES:
            raise PlanError(f"unknown aggregate '{self.function}'")
        if self.column is None and self.function != "count":
            raise PlanError(f"{self.function} needs a column")

    def sql(self) -> str:
        return f'{self.function}("{self.column}")' if self.column else "count(*)"


@dataclass(frozen=True)
class GroupBy(Plan):
    source: Plan
    keys: tuple[str, ...]
    measures: tuple[tuple[str, Aggregate], ...]

    def __post_init__(self) -> None:
        if not self.keys:
            raise PlanError("group_by needs at least one key")
        _check_known(self.keys, self.source.columns)
        _check_known([m.column for _, m in self.measures if m.column], self.source.columns)
        _check_unique(self.columns)

    @cached_property
    def columns(self) -> tuple[str, ...]:  # type: ignore[override]
        return self.keys + tuple(name for name, _ in self.measures)

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.source,)

    def sql(self) -> str:
        measures = [f'{measure.sql()} AS "{name}"' for name, measure in self.measures]
        outputs = ", ".join([f'"{k}"' for k in self.keys] + measures)
        return f"SELECT {outputs} FROM ({self.source.sql()}) GROUP BY {_list(self.keys)}"

    def label(self) -> str:
        return f"group by {', '.join(self.keys)}"


@dataclass(frozen=True)
class Distinct(Plan):
    source: Plan

    @property
    def columns(self) -> tuple[str, ...]:
        return self.source.columns

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.source,)

    def sql(self) -> str:
        return f"SELECT DISTINCT * FROM ({self.source.sql()})"


@dataclass(frozen=True)
class UnionAll(Plan):
    first: Plan
    second: Plan

    def __post_init__(self) -> None:
        if self.first.columns != self.second.columns:
            raise PlanError("both sides of a union need the same columns in the same order")

    @property
    def columns(self) -> tuple[str, ...]:
        return self.first.columns

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.first, self.second)

    def sql(self) -> str:
        return f"({self.first.sql()}) UNION ALL ({self.second.sql()})"

    def label(self) -> str:
        return "union all"


@dataclass(frozen=True)
class TopK(Plan):
    """The first rows of each partition, with their position. Ties are settled by the whole row."""

    source: Plan
    limit: int
    per: tuple[str, ...]
    by: tuple[tuple[str, str], ...]

    def __post_init__(self) -> None:
        if self.limit < 1:
            raise PlanError("top needs a limit of at least 1")
        if not self.by or any(direction not in ("asc", "desc") for _, direction in self.by):
            raise PlanError("top needs an order: column to 'asc' or 'desc'")
        _check_known([*self.per, *(name for name, _ in self.by)], self.source.columns)
        _check_unique(self.columns)

    @property
    def order(self) -> tuple[tuple[str, str], ...]:
        named = {name for name, _ in self.by}
        return self.by + tuple((c, "asc") for c in self.source.columns if c not in named)

    @property
    def columns(self) -> tuple[str, ...]:
        return (*self.source.columns, "position")

    @property
    def inputs(self) -> tuple[Plan, ...]:
        return (self.source,)

    def sql(self) -> str:
        order = ", ".join(f'"{name}" {direction} NULLS LAST' for name, direction in self.order)
        partition = f"PARTITION BY {_list(self.per)} " if self.per else ""
        return (
            f"SELECT *, row_number() OVER ({partition}ORDER BY {order}) AS position "
            f"FROM ({self.source.sql()}) QUALIFY position <= {self.limit}"
        )

    def label(self) -> str:
        return f"top {self.limit} per {', '.join(self.per) or 'everything'}"


def count(column: str | None = None) -> Aggregate:
    return Aggregate("count", column)


def total(column: str) -> Aggregate:
    return Aggregate("sum", column)


def lowest(column: str) -> Aggregate:
    return Aggregate("min", column)


def highest(column: str) -> Aggregate:
    return Aggregate("max", column)


def _list(names: Sequence[str]) -> str:
    return ", ".join(f'"{name}"' for name in names)


def _check_unique(names: Sequence[str]) -> None:
    repeated = {name for name in names if names.count(name) > 1}
    if repeated:
        raise PlanError(f"column name used twice: {', '.join(sorted(repeated))}")


def _check_known(wanted: Sequence[str | None], columns: Sequence[str]) -> None:
    missing = [str(name) for name in wanted if name not in columns]
    if missing:
        raise PlanError(f"no column {', '.join(missing)} among {', '.join(columns)}")

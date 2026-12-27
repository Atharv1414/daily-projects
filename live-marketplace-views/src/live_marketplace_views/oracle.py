"""A second opinion: the same views as SQL, calculated from the tables by DuckDB."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import duckdb

from live_marketplace_views.plan import Plan
from live_marketplace_views.tables import KeyedTable, TableSchema
from live_marketplace_views.zset import ZSet

_TYPES = {int: "BIGINT", str: "VARCHAR"}


@dataclass(frozen=True)
class Verdict:
    view: str
    rows: int
    missing: int
    unexpected: int

    @property
    def agrees(self) -> bool:
        return not self.missing and not self.unexpected


class Oracle:
    def __init__(
        self, schemas: Mapping[str, TableSchema], tables: Mapping[str, KeyedTable]
    ) -> None:
        self._db = duckdb.connect()
        for name, schema in schemas.items():
            columns = ", ".join(f'"{f.name}" {_TYPES[f.type]}' for f in schema.fields)
            self._db.execute(f"CREATE TABLE {name} ({columns})")
            rows = list(tables[name].contents())
            if rows:
                # One list per column is far faster than a statement per row.
                lists = [list(values) for values in zip(*rows, strict=True)]
                values = ", ".join(f"unnest(?::{_TYPES[f.type]}[])" for f in schema.fields)
                self._db.execute(f"INSERT INTO {name} SELECT {values}", lists)

    def calculate(self, plan: Plan) -> ZSet:
        return ZSet((row, 1) for row in self._db.execute(plan.sql()).fetchall())

    def compare(self, view: str, plan: Plan, actual: ZSet) -> Verdict:
        difference = self.calculate(plan)
        rows = len(difference)
        for row, weight in actual.items():
            difference.add(row, -weight)
        weights = [weight for _, weight in difference.items()]
        return Verdict(
            view, rows, sum(w for w in weights if w > 0), -sum(w for w in weights if w < 0)
        )

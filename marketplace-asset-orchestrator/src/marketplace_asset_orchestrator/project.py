"""Wires the engine to Tidemark's pipeline: graph, catalog, warehouse and landing zone."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .engine.assets import AssetGraph
from .engine.catalog import Catalog
from .engine.executor import Executor, RunResult
from .engine.planner import Plan, build_plan
from .engine.status import StatusResolver
from .pipeline.assets import POOL, build_graph
from .pipeline.warehouse import Warehouse


@dataclass
class Project:
    root: Path
    graph: AssetGraph
    catalog: Catalog
    warehouse: Warehouse

    @classmethod
    def open(cls, root: str | Path) -> Project:
        root = Path(root)
        (root / "landing").mkdir(parents=True, exist_ok=True)
        return cls(
            root, build_graph(), Catalog(root / "catalog.db"), Warehouse(root / "warehouse.duckdb")
        )

    def close(self) -> None:
        self.catalog.close()
        self.warehouse.close()

    @property
    def landing(self) -> Path:
        return self.root / "landing"

    @property
    def resources(self) -> dict[str, Any]:
        return {"warehouse": self.warehouse, "landing": self.landing}

    def default_as_of(self) -> date:
        """The day after the latest landed orders file: only complete days are partitions."""
        files = sorted((self.landing / "orders").glob("*.jsonl"))
        if not files:
            return date(2026, 10, 1)
        return date.fromisoformat(files[-1].stem) + timedelta(days=1)

    def resolver(self, as_of: date | None = None) -> StatusResolver:
        return StatusResolver(
            self.graph, self.catalog, as_of or self.default_as_of(), self.resources
        )

    def plan(
        self,
        select: str = "*",
        partitions: str | None = None,
        force: bool = False,
        as_of: date | None = None,
    ) -> Plan:
        return build_plan(self.resolver(as_of), self.graph.select(select), partitions, force)

    def executor(
        self,
        as_of: date | None = None,
        workers: int = 4,
        writers: int = 1,
        early_cutoff: bool = True,
    ) -> Executor:
        return Executor(
            self.graph,
            self.catalog,
            as_of or self.default_as_of(),
            self.resources,
            max_workers=workers,
            pools={POOL: writers},
            early_cutoff=early_cutoff,
            logger=logging.getLogger("tidemark"),
        )

    def materialise(
        self,
        select: str = "*",
        partitions: str | None = None,
        force: bool = False,
        early_cutoff: bool = True,
        as_of: date | None = None,
    ) -> tuple[Plan, RunResult]:
        plan = self.plan(select, partitions, force, as_of)
        return plan, self.executor(as_of, early_cutoff=early_cutoff).run(plan, select)

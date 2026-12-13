from __future__ import annotations

import shutil
import threading
import time
from collections import defaultdict
from datetime import date
from pathlib import Path

import pytest

from marketplace_asset_orchestrator.engine.assets import (
    AssetContext,
    AssetGraph,
    CheckResult,
    Dep,
    Output,
)
from marketplace_asset_orchestrator.engine.catalog import Catalog
from marketplace_asset_orchestrator.engine.executor import Executor
from marketplace_asset_orchestrator.engine.partitions import (
    DailyPartitions,
    DaysOfMonth,
    Identity,
    MonthlyPartitions,
)
from marketplace_asset_orchestrator.engine.planner import build_plan
from marketplace_asset_orchestrator.engine.status import StatusResolver
from marketplace_asset_orchestrator.pipeline.sources import generate
from marketplace_asset_orchestrator.project import Project

AS_OF = date(2026, 10, 6)
SMALL_UNTIL = date(2026, 10, 17)


class Toy:
    """A three-asset graph over in-memory 'files' with call counting.

    source (daily, fingerprint = file text) -> doubled (daily) -> monthly_total (monthly)
    """

    def __init__(self, early_cutoff: bool = True) -> None:
        self.files: dict[str, str] = {
            (date(2026, 10, 1).replace(day=d)).isoformat(): str(d) for d in range(1, 6)
        }
        self.store: dict[tuple[str, str], int] = {}
        self.calls: dict[str, int] = defaultdict(int)
        self.fail: dict[str, int] = defaultdict(int)
        self.check_ok = True
        self.graph = AssetGraph()
        self.catalog = Catalog()
        self.early_cutoff = early_cutoff
        self.sleeps: list[float] = []
        start = date(2026, 10, 1)
        toy = self

        def fingerprint(ctx: AssetContext) -> str | None:
            return toy.files.get(ctx.partition)

        @self.graph.asset(partitions=DailyPartitions(start), source_fingerprint=fingerprint)
        def source(ctx: AssetContext) -> Output:
            toy.calls["source"] += 1
            toy.store[("source", ctx.partition)] = int(toy.files[ctx.partition])
            return Output(rows=1)

        @self.graph.asset(
            partitions=DailyPartitions(start), deps=(Dep("source", Identity()),), retries=2
        )
        def doubled(ctx: AssetContext) -> Output:
            toy.calls["doubled"] += 1
            if toy.fail[ctx.partition] > 0:
                toy.fail[ctx.partition] -= 1
                raise RuntimeError("transient")
            value = toy.store[("source", ctx.partition)] * 2 % 7  # many inputs, few outputs
            toy.store[("doubled", ctx.partition)] = value
            return Output(
                rows=1, content_hash=str(value), checks=[CheckResult("ok", toy.check_ok, "toggle")]
            )

        @self.graph.asset(
            partitions=MonthlyPartitions(start), deps=(Dep("doubled", DaysOfMonth()),)
        )
        def monthly_total(ctx: AssetContext) -> Output:
            toy.calls["monthly_total"] += 1
            total = sum(toy.store[("doubled", k)] for k in ctx.upstream["doubled"])
            toy.store[("monthly_total", ctx.partition)] = total
            return Output(rows=1, content_hash=str(total))

    def resolver(self, as_of: date = AS_OF) -> StatusResolver:
        return StatusResolver(self.graph, self.catalog, as_of)

    def run(self, select: str = "*", force: bool = False, as_of: date = AS_OF, **kwargs):
        plan = build_plan(self.resolver(as_of), self.graph.select(select), None, force)
        executor = Executor(
            self.graph,
            self.catalog,
            as_of,
            early_cutoff=self.early_cutoff,
            sleep=self.sleeps.append,
            **kwargs,
        )
        return plan, executor.run(plan)


@pytest.fixture
def toy() -> Toy:
    return Toy()


class ConcurrencyProbe:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.current = 0
        self.peak = 0
        self.spans: dict[tuple[str, str], tuple[float, float]] = {}

    def __call__(self, ctx: AssetContext) -> Output:
        with self.lock:
            self.current += 1
            self.peak = max(self.peak, self.current)
        start = time.perf_counter()
        time.sleep(0.02)
        with self.lock:
            self.current -= 1
            self.spans[(ctx.asset, ctx.partition)] = (start, time.perf_counter())
        return Output(rows=1)


@pytest.fixture(scope="session")
def small_landing(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("landing-template")
    generate(root, SMALL_UNTIL, orders_per_day=120)
    return root


@pytest.fixture(scope="session")
def built_template(tmp_path_factory: pytest.TempPathFactory, small_landing: Path) -> Path:
    root = tmp_path_factory.mktemp("built-template")
    shutil.copytree(small_landing, root / "landing")
    project = Project.open(root)
    _, result = project.materialise()
    assert result.ok, result.summary()
    project.close()
    return root


@pytest.fixture
def built(tmp_path: Path, built_template: Path) -> Project:
    shutil.copytree(built_template, tmp_path / "p")
    project = Project.open(tmp_path / "p")
    yield project
    project.close()

"""Declarative scheduling: instead of "run job X at 02:00", each tick asks what is missing or
stale in the recent window and materialises exactly that. Freshness policies then report which
assets are late for their consumers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from .assets import AssetGraph
from .catalog import Catalog
from .executor import Executor, RunResult
from .planner import Plan, build_plan
from .status import StatusResolver


@dataclass(frozen=True)
class FreshnessViolation:
    asset: str
    partition: str
    deadline: datetime
    problem: str


def tick(
    graph: AssetGraph,
    catalog: Catalog,
    as_of: date,
    resources: dict[str, Any],
    *,
    lookback_days: int = 45,
    executor_options: dict[str, Any] | None = None,
) -> tuple[Plan, RunResult]:
    """Plans every stale partition from ``as_of - lookback_days`` onwards, and runs it."""
    resolver = StatusResolver(graph, catalog, as_of, resources)
    since = (as_of - timedelta(days=lookback_days)).isoformat()
    plan = build_plan(resolver, graph.topo_order(), f"{since}..")
    executor = Executor(graph, catalog, as_of, resources, **(executor_options or {}))
    return plan, executor.run(plan, selection=f"tick {as_of}")


def freshness_report(
    graph: AssetGraph, catalog: Catalog, as_of: date, now: datetime, resources: dict[str, Any]
) -> list[FreshnessViolation]:
    """Yesterday's partition of each asset with a policy must be current by its deadline."""
    resolver = StatusResolver(graph, catalog, as_of, resources)
    yesterday = (as_of - timedelta(days=1)).isoformat()
    violations: list[FreshnessViolation] = []
    for name in graph.topo_order():
        policy = graph[name].freshness
        if policy is None:
            continue
        deadline = datetime.combine(as_of, datetime.min.time()).replace(
            hour=policy.deadline_hour, tzinfo=now.tzinfo
        )
        if now < deadline or yesterday not in resolver.keys(name):
            continue
        status = resolver.status(name, yesterday)
        if status.unavailable:
            violations.append(FreshnessViolation(name, yesterday, deadline, "source unavailable"))
        elif status.stale:
            problem = "never built" if "missing" in status.reasons else "stale"
            violations.append(FreshnessViolation(name, yesterday, deadline, problem))
    return violations

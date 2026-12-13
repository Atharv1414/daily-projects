"""Runs a plan: dependency-ordered, parallel within limits, with retries and early cutoff.

* A step starts when every planned upstream step finished as ``success`` or ``cutoff``. If one
  failed, the step and everything below it are recorded as ``skipped``.
* Pools cap how many steps of a kind run at once (DuckDB has one writer, so warehouse steps share
  a pool of 1 by default; pure-Python steps can fan out).
* A *conditional* step (stale only because something upstream was stale) is re-checked just
  before it runs. If every upstream partition it reads came back with the same data version, it
  is recorded as ``cutoff`` and nothing is recomputed.
* Exceptions are retried with exponential backoff up to the asset's ``retries``. Failing blocking
  checks are not retried: bad data does not get better by asking again.
"""

from __future__ import annotations

import logging
import time
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from .assets import AssetContext, AssetGraph, Output
from .catalog import Catalog
from .planner import Plan, Step
from .status import StatusResolver, derived_version, input_key

OK_STATUSES = {"success", "cutoff"}


@dataclass
class StepResult:
    asset: str
    partition: str
    status: str
    attempts: int = 0
    data_version: str | None = None
    rows: int = 0
    seconds: float = 0.0
    error: str | None = None


@dataclass
class RunResult:
    run_id: str
    results: list[StepResult] = field(default_factory=list)
    seconds: float = 0.0

    def count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    @property
    def ok(self) -> bool:
        return all(r.status in OK_STATUSES for r in self.results)

    def summary(self) -> str:
        parts = [
            f"{s}={self.count(s)}"
            for s in ("success", "cutoff", "failed", "check_failed", "skipped")
            if self.count(s)
        ]
        return f"run {self.run_id}: {', '.join(parts) or 'nothing to do'} in {self.seconds:.2f}s"


class Executor:
    def __init__(
        self,
        graph: AssetGraph,
        catalog: Catalog,
        as_of: date,
        resources: dict[str, Any] | None = None,
        *,
        max_workers: int = 4,
        pools: dict[str, int] | None = None,
        early_cutoff: bool = True,
        backoff_seconds: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
        logger: logging.Logger | None = None,
    ) -> None:
        self.graph = graph
        self.catalog = catalog
        self.as_of = as_of
        self.resources = resources or {}
        self.max_workers = max_workers
        self.pools = pools or {}
        self.early_cutoff = early_cutoff
        self.backoff_seconds = backoff_seconds
        self.sleep = sleep
        self.log = logger or logging.getLogger("tidemark.executor")

    def run(self, plan: Plan, selection: str = "*") -> RunResult:
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
        self.catalog.start_run(run_id, selection)
        started = time.perf_counter()
        result = RunResult(run_id)
        steps = {s.key: s for s in plan.steps}
        status: dict[tuple[str, str], str] = {}
        running: dict[Future[StepResult], Step] = {}
        in_pool: dict[str, int] = {}
        pending = [s.key for s in plan.steps]

        with ThreadPoolExecutor(max_workers=self.max_workers) as pool:
            while pending or running:
                progressed = True
                while progressed:
                    progressed = False
                    for key in list(pending):
                        ups = plan.deps.get(key, set())
                        if any(u in status and status[u] not in OK_STATUSES for u in ups):
                            pending.remove(key)
                            status[key] = "skipped"
                            result.results.append(self._skip(run_id, steps[key]))
                            progressed = True
                            continue
                        if not all(u in status for u in ups):
                            continue
                        step = steps[key]
                        name = self.graph[step.asset].pool
                        if name is not None and in_pool.get(name, 0) >= self.pools.get(name, 1):
                            continue
                        if len(running) >= self.max_workers:
                            break
                        pending.remove(key)
                        if name is not None:
                            in_pool[name] = in_pool.get(name, 0) + 1
                        running[pool.submit(self._execute, run_id, step)] = step
                        progressed = True
                if not running:
                    if pending:  # Unreachable dependencies: should not happen with a valid plan.
                        raise RuntimeError(f"deadlock with {len(pending)} steps pending")
                    break
                done, _ = wait(list(running), return_when=FIRST_COMPLETED)
                for fut in done:
                    step = running.pop(fut)
                    name = self.graph[step.asset].pool
                    if name is not None:
                        in_pool[name] -= 1
                    step_result = fut.result()
                    status[step.key] = step_result.status
                    result.results.append(step_result)

        result.seconds = time.perf_counter() - started
        final = "success" if result.ok else ("failed" if not result.count("success") else "partial")
        self.catalog.finish_run(run_id, final if result.results else "success")
        self.log.info(result.summary())
        return result

    def _skip(self, run_id: str, step: Step) -> StepResult:
        self.catalog.record(
            run_id, step.asset, step.partition, "skipped", attempt=0, error="upstream failed"
        )
        return StepResult(step.asset, step.partition, "skipped", error="upstream failed")

    def _execute(self, run_id: str, step: Step) -> StepResult:
        asset = self.graph[step.asset]
        started_wall = datetime.now(UTC).isoformat(timespec="milliseconds")
        t0 = time.perf_counter()
        resolver = StatusResolver(self.graph, self.catalog, self.as_of, self.resources)

        if step.conditional and self.early_cutoff:
            reasons, _ = resolver.own_reasons(step.asset, step.partition)
            if not reasons:
                self.catalog.record(
                    run_id, step.asset, step.partition, "cutoff", attempt=0, started_at=started_wall
                )
                return StepResult(
                    step.asset, step.partition, "cutoff", seconds=time.perf_counter() - t0
                )

        upstream = self.graph.upstream_partitions(step.asset, step.partition, self.as_of)
        inputs = {
            k: v or "" for k, v in resolver.expected_inputs(step.asset, step.partition).items()
        }
        fingerprint = resolver.fingerprint(step.asset, step.partition) if asset.is_source else None
        ctx = AssetContext(
            step.asset, step.partition, self.as_of, upstream, self.resources, self.log
        )

        attempt = 0
        while True:
            attempt += 1
            try:
                output = asset.fn(ctx)
                if not isinstance(output, Output):
                    raise TypeError(f"{step.asset} returned {type(output).__name__}, not Output")
                break
            except Exception as exc:  # noqa: BLE001 - any asset failure is recorded, not raised
                if attempt <= asset.retries:
                    delay = self.backoff_seconds * 2 ** (attempt - 1)
                    self.log.warning(
                        "%s[%s] attempt %d failed (%s); retrying in %.2fs",
                        step.asset,
                        step.partition,
                        attempt,
                        exc,
                        delay,
                    )
                    self.sleep(delay)
                    continue
                error = "".join(traceback.format_exception_only(exc)).strip()
                self.catalog.record(
                    run_id,
                    step.asset,
                    step.partition,
                    "failed",
                    attempt=attempt,
                    error=error,
                    started_at=started_wall,
                )
                return StepResult(
                    step.asset,
                    step.partition,
                    "failed",
                    attempt,
                    seconds=time.perf_counter() - t0,
                    error=error,
                )

        checks = [(c.name, c.passed, c.blocking, c.detail) for c in output.checks]
        if any(c.blocking and not c.passed for c in output.checks):
            failed = "; ".join(f"{c.name}: {c.detail}" for c in output.checks if not c.passed)
            self.catalog.record(
                run_id,
                step.asset,
                step.partition,
                "check_failed",
                attempt=attempt,
                rows=output.rows,
                error=failed,
                checks=checks,
                started_at=started_wall,
            )
            return StepResult(
                step.asset,
                step.partition,
                "check_failed",
                attempt,
                rows=output.rows,
                seconds=time.perf_counter() - t0,
                error=failed,
            )

        if asset.is_source:
            version = fingerprint or ""
        elif self.early_cutoff and output.content_hash:
            version = output.content_hash
        else:
            version = derived_version(asset.code_version, inputs)
        self.catalog.record(
            run_id,
            step.asset,
            step.partition,
            "success",
            attempt=attempt,
            data_version=version,
            code_version=asset.code_version,
            input_versions=inputs,
            rows=output.rows,
            checks=checks,
            started_at=started_wall,
        )
        return StepResult(
            step.asset,
            step.partition,
            "success",
            attempt,
            version,
            output.rows,
            time.perf_counter() - t0,
        )


__all__ = ["Executor", "RunResult", "StepResult", "input_key"]

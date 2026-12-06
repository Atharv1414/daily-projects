"""The end-to-end demo scenario, shared by the CLI and the integration tests.

1. A pharmacy chain has been trading for a while; its change log has been purged (retention),
   so the warehouse must start from a snapshot.
2. The snapshot runs while the shops keep trading, over a transport that duplicates and
   reorders deliveries.
3. Streaming continues. Mid-way the source adds a column (online schema change).
4. The pipeline crashes mid-batch and a new process carries on from the checkpoint.
5. Someone changes a column type upstream: the table is halted, its changes quarantined, and
   it is rebuilt with a resnapshot.
6. Everything is reconciled against the source.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from .config import Settings
from .log import ChaosSettings, ChaoticTransport
from .model import TABLES
from .pipeline import ReplicationPipeline, RunStats
from .reconcile import TableReconciliation, reconcile_all
from .source import SourceDatabase
from .warehouse import Warehouse
from .workload import Workload


class SimulatedCrash(RuntimeError):
    pass


def _crash_on_call(apply: Callable[..., None], n: int) -> Callable[..., None]:
    """Wraps Warehouse.apply so that its n-th call dies like a killed process."""
    calls = {"n": 0}

    def wrapped(*args, **kwargs) -> None:
        calls["n"] += 1
        if calls["n"] == n:
            raise SimulatedCrash("process killed mid-batch")
        apply(*args, **kwargs)

    return wrapped


@dataclass(frozen=True)
class RoundMetrics:
    round_no: int
    applied: int
    quarantined: int
    seconds: float
    lag_after: int


@dataclass
class ScenarioResult:
    history_steps: int
    purged_log_entries: int
    snapshot_rows: int
    snapshot_superseded: int
    streamed_steps: int
    events_applied: int
    duplicates_dropped: int
    out_of_order_runs: int
    batches: int
    apply_seconds: float
    crash_recovered: bool
    halted_reason: str | None
    quarantined: int
    resnapshot_rows: int
    reconciliation: list[TableReconciliation]
    dq_counts: dict[str, int]
    erased_patients: int
    rounds: list[RoundMetrics] = field(default_factory=list)
    source: SourceDatabase | None = None
    warehouse: Warehouse | None = None


def run_scenario(
    patients: int = 2_000,
    history_steps: int = 20_000,
    stream_rounds: int = 20,
    steps_per_round: int = 1_000,
    seed: int = 7,
    warehouse_path: str = ":memory:",
    log: Callable[[str], None] = lambda _msg: None,
) -> ScenarioResult:
    clock_start = datetime(2026, 10, 5, 8, 30)
    source = SourceDatabase()
    workload = Workload(source, seed=seed, start=clock_start)
    workload.seed_reference_data(patients)
    workload.run(history_steps)
    purged = source.purge_log(source.max_lsn() + 1)
    log(
        f"source: {history_steps:,} transactions of history, change log purged ({purged:,} entries)"
    )

    warehouse = Warehouse(warehouse_path)
    settings = Settings()
    settings.on_chunk_read = lambda: workload.run(3)  # writes racing each chunk's SELECT
    transport = ChaoticTransport(ChaosSettings(duplicate_rate=0.10, swap_rate=0.20, max_batch=400))

    def make_pipeline() -> ReplicationPipeline:
        return ReplicationPipeline(
            source, warehouse, settings, transport, clock=lambda: workload.clock
        )

    pipeline = make_pipeline()
    pipeline.bootstrap(between_chunks=lambda: workload.run(10))
    log(
        f"snapshot: {pipeline.stats.snapshot_rows:,} rows read while trading continued, "
        f"{pipeline.stats.snapshot_rows_superseded} superseded by newer log events"
    )

    rounds: list[RoundMetrics] = []
    crash_recovered = False
    halted_reason: str | None = None
    resnapshot_rows = 0
    totals = RunStats()

    def absorb(stats: RunStats) -> None:
        for name in (
            "events_applied",
            "batches",
            "seconds_applying",
            "quarantined",
            "snapshot_rows",
            "snapshot_rows_superseded",
        ):
            setattr(totals, name, getattr(totals, name) + getattr(stats, name))

    for round_no in range(1, stream_rounds + 1):
        workload.run(steps_per_round)
        if round_no == stream_rounds // 4:
            source.add_column("patient", "exemption_code", "TEXT", workload.tick())
            workload.with_exemptions = True
            log("schema: source added patient.exemption_code (online, nullable)")
        if round_no == stream_rounds // 2:
            # Crash part-way through applying: the batch rolls back, the checkpoint stays put.
            real_apply = warehouse.apply
            warehouse.apply = _crash_on_call(real_apply, 3)  # type: ignore[method-assign]
            try:
                pipeline.sync()
            except SimulatedCrash:
                checkpoint = warehouse.checkpoint()
                log(f"crash: process killed mid-batch; checkpoint stays at LSN {checkpoint:,}")
            finally:
                warehouse.apply = real_apply  # type: ignore[method-assign]
            absorb(pipeline.stats)
            transport_stats = (pipeline.buffer.duplicates, pipeline.buffer.out_of_order)
            pipeline = make_pipeline()  # a fresh process: only the warehouse survives
            pipeline.buffer.duplicates, pipeline.buffer.out_of_order = transport_stats
            crash_recovered = True
        if round_no == (3 * stream_rounds) // 4:
            columns = dict(source.columns("stock"))
            columns["on_hand"] = "TEXT"
            source.announce_schema("stock", columns, workload.tick())
            log("schema: upstream changed stock.on_hand from INTEGER to TEXT")
        before = (pipeline.stats.events_applied, pipeline.stats.quarantined)
        started = time.perf_counter()
        pipeline.sync()
        rounds.append(
            RoundMetrics(
                round_no,
                pipeline.stats.events_applied - before[0],
                pipeline.stats.quarantined - before[1],
                time.perf_counter() - started,
                pipeline.lag,
            )
        )
        if halted_reason is None and "stock" in warehouse.halted():
            halted_reason = warehouse.halted()["stock"]
            log(f"halt: stock halted ({halted_reason}); its changes go to quarantine")
    started = time.perf_counter()
    if "stock" in warehouse.halted():
        resnapshot_rows = pipeline.resnapshot("stock")
        pipeline.sync()
        log(
            f"resnapshot: stock rebuilt from {resnapshot_rows} rows "
            f"in {time.perf_counter() - started:.2f}s"
        )
    absorb(pipeline.stats)

    reconciliation = reconcile_all(source, warehouse)
    dq = dict(warehouse.query("SELECT rule, count(*) FROM dq_issues GROUP BY rule ORDER BY rule"))
    erased = warehouse.query(
        "SELECT count(*) FROM silver_patient WHERE _deleted AND nhs_number IS NULL "
        "AND full_name IS NULL"
    )[0][0]
    quarantined = warehouse.query("SELECT count(*) FROM quarantine")[0][0]
    return ScenarioResult(
        history_steps=history_steps,
        purged_log_entries=purged,
        snapshot_rows=totals.snapshot_rows,
        snapshot_superseded=totals.snapshot_rows_superseded,
        streamed_steps=stream_rounds * steps_per_round,
        events_applied=totals.events_applied,
        duplicates_dropped=pipeline.buffer.duplicates,
        out_of_order_runs=pipeline.buffer.out_of_order,
        batches=totals.batches,
        apply_seconds=totals.seconds_applying,
        crash_recovered=crash_recovered,
        halted_reason=halted_reason,
        quarantined=quarantined,
        resnapshot_rows=resnapshot_rows,
        reconciliation=reconciliation,
        dq_counts=dq,
        erased_patients=erased,
        rounds=rounds,
        source=source,
        warehouse=warehouse,
    )


__all__ = ["TABLES", "RoundMetrics", "ScenarioResult", "SimulatedCrash", "run_scenario"]

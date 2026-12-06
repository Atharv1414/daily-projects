"""Command line: ``pharmacy-cdc demo`` and ``pharmacy-cdc bench``."""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from . import marts
from .config import Settings
from .pipeline import ReplicationPipeline
from .report import write_charts
from .scenario import run_scenario
from .source import SourceDatabase
from .warehouse import Warehouse
from .workload import Workload


def _table(rows: list[tuple], headers: list[str]) -> str:
    widths = [max(len(str(h)), *(len(str(r[i])) for r in rows)) for i, h in enumerate(headers)]
    line = "  ".join(str(h).ljust(w) for h, w in zip(headers, widths, strict=True))
    out = [line, "  ".join("-" * w for w in widths)]
    out += ["  ".join(str(v).ljust(w) for v, w in zip(r, widths, strict=True)) for r in rows]
    return "\n".join(out)


def demo(args: argparse.Namespace) -> int:
    result = run_scenario(
        patients=args.patients,
        history_steps=args.history,
        stream_rounds=args.rounds,
        steps_per_round=args.steps,
        log=print,
    )
    print(
        f"\nstreamed {result.streamed_steps:,} transactions: {result.events_applied:,} change "
        f"events applied in {result.batches} batches ({result.apply_seconds:.1f}s applying)"
    )
    print(
        f"transport faults absorbed: {result.duplicates_dropped:,} duplicate events dropped, "
        f"{result.out_of_order_runs:,} out-of-order runs re-sequenced"
    )
    print(
        f"crash recovered from checkpoint: {result.crash_recovered}; "
        f"quarantined while halted: {result.quarantined}"
    )
    print("\nReconciliation (bucketed MD5 checksums, live rows)")
    print(
        _table(
            [
                (
                    r.table,
                    r.source_rows,
                    r.warehouse_rows,
                    r.buckets_differing,
                    "match"
                    if r.ok
                    else f"{len(r.missing)} missing, {len(r.extra)} extra, "
                    f"{len(r.different)} different",
                )
                for r in result.reconciliation
            ],
            ["table", "source", "warehouse", "buckets differing", "result"],
        )
    )
    print("\nData-quality issues recorded (rows still replicated)")
    print(_table(sorted(result.dq_counts.items()), ["rule", "events"]))
    print(f"\nerased patients with no personal data left in silver: {result.erased_patients}")

    warehouse = result.warehouse
    assert warehouse is not None
    marts.build(warehouse)
    print("\nTurnaround, received to dispensed (gold.mart_turnaround)")
    print(
        _table(
            warehouse.query(
                "SELECT pharmacy, dispensed, median_hours, p90_hours FROM mart_turnaround "
                "ORDER BY median_hours DESC LIMIT 5"
            ),
            ["pharmacy", "dispensed", "median h", "p90 h"],
        )
    )
    print("\nOwings by drug (top 5)")
    print(
        _table(
            warehouse.query(
                "SELECT drug_code, items, owed_items, owing_pct FROM mart_owings "
                "ORDER BY owing_pct DESC LIMIT 5"
            ),
            ["drug", "items", "owed", "owing %"],
        )
    )
    print("\nTime in each prescription status, from SCD2 history")
    print(
        _table(
            warehouse.query(
                "SELECT status, periods, median_hours FROM mart_status_durations ORDER BY status"
            ),
            ["status", "periods", "median h"],
        )
    )
    if args.charts:
        paths = write_charts(result, Path(args.charts))
        print("\ncharts: " + ", ".join(str(p) for p in paths))
    return 0 if all(r.ok for r in result.reconciliation) else 1


def bench(args: argparse.Namespace) -> int:
    """Throughput of snapshot and streaming apply without transport faults."""
    source = SourceDatabase()
    workload = Workload(source, seed=3)
    workload.seed_reference_data(args.patients)
    workload.run(args.history)
    source.purge_log(source.max_lsn() + 1)
    warehouse = Warehouse()
    pipeline = ReplicationPipeline(source, warehouse, Settings())
    started = time.perf_counter()
    pipeline.bootstrap()
    snap = time.perf_counter() - started
    print(
        f"snapshot: {pipeline.stats.snapshot_rows:,} rows in {snap:.2f}s "
        f"({pipeline.stats.snapshot_rows / snap:,.0f} rows/s)"
    )
    workload.run(args.stream)
    before = pipeline.stats.events_applied
    started = time.perf_counter()
    pipeline.sync()
    took = time.perf_counter() - started
    applied = pipeline.stats.events_applied - before
    print(
        f"streaming: {applied:,} change events in {took:.2f}s ({applied / took:,.0f} events/s, "
        f"{pipeline.stats.batches} batches)"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pharmacy-cdc", description=__doc__)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo", help="run the end-to-end scenario and reconcile")
    d.add_argument("--patients", type=int, default=2_000)
    d.add_argument("--history", type=int, default=20_000)
    d.add_argument("--rounds", type=int, default=20)
    d.add_argument("--steps", type=int, default=1_000)
    d.add_argument("--charts", default=None, help="folder to write PNG charts into")
    b = sub.add_parser("bench", help="measure snapshot and streaming throughput")
    b.add_argument("--patients", type=int, default=20_000)
    b.add_argument("--history", type=int, default=100_000)
    b.add_argument("--stream", type=int, default=50_000)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    return demo(args) if args.command == "demo" else bench(args)


if __name__ == "__main__":
    raise SystemExit(main())

"""End-to-end scenario: eight days of cycle-hire trips through the table format.

Each step is something a real trips table has to survive, and each one is
checked, not just run:

1. Hourly micro-batch ingestion (lots of small files).
2. Partition + min/max pruning on a time-window query.
3. Small-file compaction (same rows, far fewer files).
4. A corrected full-day re-delivery (idempotent partition overwrite).
5. Schema evolution: add ``bike_type``, rename ``duration_s`` (no rewrite).
6. A replayed batch creates duplicates; roll back to the last good snapshot.
7. Four concurrent writers append the last day (optimistic commit retries).
8. A GDPR erasure collides with compaction (conflict detected, re-planned).
9. Time travel still shows the erased rows until snapshots are expired.
10. Orphan files from a crashed writer are cleaned up.
"""

from __future__ import annotations

import shutil
import threading
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.compute as pc

from .datagen import apply_dock_clock_fault, for_day, generate_trips, hourly_batches
from .errors import CommitConflictError, SnapshotNotFoundError
from .maintenance import compact, expire_snapshots, prepare_compaction, remove_orphan_files
from .table import Table

START = date(2026, 11, 2)
DAYS = 8
FAULT_DAY = date(2026, 11, 4)


@dataclass
class Step:
    title: str
    lines: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)


@dataclass
class DemoReport:
    steps: list[Step] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)

    @property
    def all_checks_pass(self) -> bool:
        return all(ok for s in self.steps for ok in s.checks.values())

    def render(self) -> str:
        out = []
        for i, step in enumerate(self.steps, start=1):
            out.append(f"[{i}] {step.title}")
            out.extend(f"    {line}" for line in step.lines)
            out.extend(f"    {'PASS' if ok else 'FAIL'}  {name}" for name, ok in step.checks.items())
        status = "ALL CHECKS PASSED" if self.all_checks_pass else "SOME CHECKS FAILED"
        n = sum(len(s.checks) for s in self.steps)
        out.append(f"\n{status} ({n} checks)")
        return "\n".join(out)


def fingerprint(data: pa.Table) -> tuple[int, int]:
    """Order-independent (row count, content hash) used to prove two reads are identical."""
    con = duckdb.connect()
    con.register("t", data)
    row = con.execute(
        "SELECT count(*), coalesce(bit_xor(hash(trip_id, ended_at, fare_gbp)), 0) FROM t"
    ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


def query(sql: str, **tables: pa.Table) -> list[tuple]:
    con = duckdb.connect()
    for name, data in tables.items():
        con.register(name, data)
    return con.execute(sql).fetchall()


def _without_bike_type(data: pa.Table) -> pa.Table:
    return data.drop_columns(["bike_type"])


def run_demo(workdir: str | Path, seed: int = 42, weekday_trips: int = 1300) -> DemoReport:
    """Run the full scenario in ``workdir`` (recreated from scratch) and return the report."""
    workdir = Path(workdir)
    shutil.rmtree(workdir, ignore_errors=True)
    location = workdir / "trips"
    report = DemoReport()

    truth = generate_trips(START, DAYS, seed=seed, weekday_trips=weekday_trips)
    day = [START + timedelta(days=i) for i in range(DAYS)]
    started_day = pc.cast(pc.cast(truth["started_at"], pa.date32()), pa.date32())
    phase_a = truth.filter(pc.less(started_day, pa.scalar(day[5])))  # days 1-5
    phase_b = truth.filter(pc.and_(pc.greater_equal(started_day, day[5]), pc.less(started_day, day[7])))
    phase_c = truth.filter(pc.equal(started_day, day[7]))  # day 8

    table = Table.create(location, target_file_rows=2_000)

    # 1. Hourly ingestion, with a dock clock fault on one day ------------------------------------
    step = Step("Hourly micro-batch ingestion (days 1-5, schema v0)")
    delivered = apply_dock_clock_fault(phase_a, FAULT_DAY)
    batches = hourly_batches(_without_bike_type(delivered))
    for _hour, batch in batches:
        table.append(batch)
    files = table.live_files()
    step.lines += [
        f"{len(batches)} hourly batches -> {len(batches)} commits, {len(files)} data files, "
        f"{sum(f.record_count for f in files):,} rows",
        f"average file: {sum(f.record_count for f in files) / len(files):.0f} rows (target 2,000)",
    ]
    step.checks["every delivered row is readable"] = table.read().num_rows == phase_a.num_rows
    report.metrics["files_before_compaction"] = len(files)
    report.steps.append(step)

    # 2. Pruning ----------------------------------------------------------------------------------
    window = "started_at >= 2026-11-05T08:00:00 AND started_at < 2026-11-05T09:00:00"
    step = Step("Time-window query: partition + min/max pruning")
    plan = table.scan(window)
    rows = plan.to_arrow().num_rows
    step.lines += [
        f"WHERE {window}",
        f"{plan.total_files} files -> {plan.pruned_by_partition} pruned by partition, "
        f"{plan.pruned_by_stats} by min/max stats -> {plan.files_scanned} read ({rows} rows)",
    ]
    full = table.read()
    exact = full.filter(table.scan(window).filter.mask(full)).num_rows
    step.checks["pruned scan returns exactly the rows a full scan does"] = rows == exact
    report.metrics["window_files_scanned_before"] = plan.files_scanned
    report.steps.append(step)

    # 3. Compaction -------------------------------------------------------------------------------
    step = Step("Small-file compaction")
    before = fingerprint(table.read())
    result = compact(table)
    assert result is not None
    after = fingerprint(table.read())
    plan = table.scan(window)
    step.lines += [
        f"{result.files_removed} small files in {result.partitions_rewritten} partitions -> "
        f"{result.files_added} files ({result.records:,} rows rewritten)",
        f"same window query now reads {plan.files_scanned} file(s) of {plan.total_files}",
    ]
    step.checks["content identical before and after (row count + hash)"] = before == after
    report.metrics["files_after_compaction"] = len(table.live_files())
    report.steps.append(step)

    # 4. Corrected re-delivery ----------------------------------------------------------------------
    step = Step(f"Corrected re-delivery of {FAULT_DAY} (dock clocks ran an hour fast)")
    fault_filter = (
        f"started_at >= {FAULT_DAY}T00:00:00 AND started_at < {FAULT_DAY + timedelta(days=1)}T00:00:00"
    )
    bad_fares = pc.sum(table.read(fault_filter)["fare_gbp"]).as_py()
    corrected = _without_bike_type(for_day(phase_a, FAULT_DAY))
    table.overwrite_partitions(corrected)
    once = fingerprint(table.read())
    table.overwrite_partitions(corrected)  # the supplier sends it twice
    twice = fingerprint(table.read())
    good_fares = pc.sum(table.read(fault_filter)["fare_gbp"]).as_py()
    step.lines += [
        f"fares on {FAULT_DAY}: £{bad_fares:,.2f} as first delivered -> £{good_fares:,.2f} corrected "
        f"(£{bad_fares - good_fares:,.2f} over-charge removed)",
    ]
    step.checks["re-running the overwrite changes nothing (idempotent)"] = once == twice
    step.checks["corrected day matches the source exactly"] = fingerprint(
        table.read(fault_filter)
    ) == fingerprint(corrected)
    report.metrics["overcharge_removed_gbp"] = round(bad_fares - good_fares, 2)
    report.steps.append(step)

    # 5. Schema evolution ---------------------------------------------------------------------------
    step = Step("Schema evolution without rewriting data")
    files_before = {f.path for f in table.live_files()}
    table.add_column("bike_type", "string", "classic or ebike; null before the column existed")
    table.rename_column("duration_s", "duration_seconds")
    for _hour, batch in hourly_batches(phase_b):
        table.append(batch.rename_columns({"duration_s": "duration_seconds"}))
    data = table.read()
    old_rows = table.read("started_at < 2026-11-07T00:00:00")
    by_type = query(
        "SELECT coalesce(bike_type, '(not recorded)') AS t, count(*), round(avg(duration_seconds) / 60, 1) "
        "FROM trips GROUP BY 1 ORDER BY 1",
        trips=data,
    )
    step.lines += [f"schema v{table.schema.schema_id}: {', '.join(table.schema.names)}"]
    step.lines += [f"{t:>15}: {n:>6,} trips, avg {m} min" for t, n, m in by_type]
    step.checks["old files read under new column name"] = old_rows["duration_seconds"].null_count == 0
    step.checks["old rows have null bike_type"] = old_rows["bike_type"].null_count == old_rows.num_rows
    step.checks["no existing data file was rewritten"] = files_before <= {f.path for f in table.live_files()}
    report.steps.append(step)

    # 6. Replayed batch -> rollback ----------------------------------------------------------------
    step = Step("Replayed batch detected and rolled back")
    good = table.metadata.current_snapshot_id
    assert good is not None
    _hour, last_batch = hourly_batches(phase_b)[-1]
    table.append(last_batch.rename_columns({"duration_s": "duration_seconds"}))
    dupes = query("SELECT count(*) - count(DISTINCT trip_id) FROM trips", trips=table.read())[0][0]
    table.rollback_to(good)
    dupes_after = query("SELECT count(*) - count(DISTINCT trip_id) FROM trips", trips=table.read())[0][0]
    step.lines += [f"replay added {dupes} duplicate trip(s); rolled back to snapshot {good}"]
    step.checks["no duplicates after rollback"] = dupes > 0 and dupes_after == 0
    report.steps.append(step)

    # 7. Concurrent writers -------------------------------------------------------------------------
    step = Step("Four concurrent writers append day 8")
    day8 = [b.rename_columns({"duration_s": "duration_seconds"}) for _h, b in hourly_batches(phase_c)]
    writers = [Table.load(location, target_file_rows=2_000) for _ in range(4)]
    barrier = threading.Barrier(len(writers))
    errors: list[BaseException] = []

    def work(i: int) -> None:
        try:
            barrier.wait()
            for batch in day8[i :: len(writers)]:
                writers[i].append(batch)
        except BaseException as exc:  # pragma: no cover - surfaced through the check below
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(len(writers))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    retries = sum(w.commit_retries for w in writers)
    step.lines += [f"{len(day8)} batches committed by 4 writers; {retries} commit race(s) lost and retried"]
    step.checks["every concurrent append landed exactly once"] = not errors and table.read().num_rows == (
        truth.num_rows
    )
    report.metrics["commit_retries"] = retries
    report.steps.append(step)

    # 8. GDPR erasure vs compaction -----------------------------------------------------------------
    step = Step("GDPR erasure races compaction")
    day8_members = set(phase_c["member_id"].drop_null().to_pylist())
    counts = query(
        "SELECT member_id, count(*) FROM trips WHERE member_id IS NOT NULL GROUP BY 1 ORDER BY 2 DESC, 1",
        trips=truth,
    )
    member = next(m for m, _n in counts if m in day8_members)
    erase = f"member_id = {member}"
    pre_delete = table.metadata.current_snapshot_id
    eraser = Table.load(location, target_file_rows=2_000)
    pending = eraser.prepare_delete(erase)
    assert pending is not None
    compaction = prepare_compaction(Table.load(location, target_file_rows=2_000))
    assert compaction is not None
    compaction.commit()
    conflicted = False
    try:
        pending.commit()
    except CommitConflictError as exc:
        conflicted = True
        step.lines += [f"first attempt rejected: {exc}"]
    snapshot, deleted = eraser.delete_where(erase)  # re-plan against the compacted table and retry
    step.lines += [
        f"erased {deleted} trip(s) for {member} in snapshot {snapshot.snapshot_id if snapshot else '-'}"
    ]
    step.checks["conflicting commit was rejected, not merged blindly"] = conflicted
    step.checks["member has no rows in the current snapshot"] = table.read(erase).num_rows == 0
    report.metrics["erased_trips"] = deleted
    report.steps.append(step)

    # 9. Time travel + expiry -----------------------------------------------------------------------
    step = Step("Time travel, then snapshot expiry makes the erasure final")
    assert pre_delete is not None
    historic = table.read(erase, snapshot_id=pre_delete).num_rows
    on_disk_before = _rows_on_disk(location, member)
    expiry = expire_snapshots(table, retain_last=1)
    try:
        table.read(erase, snapshot_id=pre_delete)
        travel_blocked = False
    except SnapshotNotFoundError:
        travel_blocked = True
    on_disk_after = _rows_on_disk(location, member)
    step.lines += [
        f"snapshot {pre_delete} still shows {historic} trip(s) for {member}; "
        f"{on_disk_before} row(s) remain in Parquet files on disk",
        f"expired {expiry.snapshots_expired} snapshots, deleted {expiry.data_files_deleted} data files "
        f"and {expiry.manifests_deleted} manifests; rows on disk now: {on_disk_after}",
    ]
    step.checks["time travel saw the pre-erasure rows"] = historic == deleted
    step.checks["after expiry the rows are physically gone"] = travel_blocked and on_disk_after == 0
    report.steps.append(step)

    # 10. Orphans ---------------------------------------------------------------------------------
    step = Step("Orphan cleanup after a crashed writer")
    crashed = Table.load(location, target_file_rows=2_000)
    crashed.write_data_files(table.read("started_at < 2026-11-02T06:00:00"))  # written, never committed
    orphans = remove_orphan_files(table, older_than_s=0)
    final = table.read()
    expected = truth.num_rows - deleted
    step.lines += [f"removed {len(orphans)} uncommitted file(s)"]
    step.checks["orphans removed, table unchanged"] = len(orphans) > 0 and final.num_rows == expected
    report.steps.append(step)

    # Final reconciliation against the source of truth ----------------------------------------------
    step = Step("Final reconciliation against the generated source")
    source = truth.filter(pc.invert(pc.fill_null(pc.equal(truth["member_id"], member), False)))
    source = source.rename_columns(
        [c if c != "duration_s" else "duration_seconds" for c in source.column_names]
    )
    meta = table.refresh()
    step.lines += [
        f"{final.num_rows:,} rows in {len(table.live_files())} files; "
        f"{len(meta.snapshots)} snapshot(s) retained; metadata version {meta.version}",
    ]
    step.checks["row count and content hash match the source"] = fingerprint(final) == fingerprint(source)
    report.metrics["final_rows"] = final.num_rows
    report.metrics["final_files"] = len(table.live_files())
    report.steps.append(step)
    return report


def _rows_on_disk(location: Path, member: str) -> int:
    """Count a member's rows across every Parquet file on disk, referenced or not."""
    pattern = str(location / "data" / "**" / "*.parquet")
    row = (
        duckdb.connect()
        .execute(
            f"SELECT count(*) FROM read_parquet('{pattern}', union_by_name = true) WHERE member_id = ?",
            [member],
        )
        .fetchone()
    )
    assert row is not None
    return int(row[0])


def timestamp_label(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")

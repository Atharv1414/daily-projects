import json
import threading
from datetime import datetime, timedelta

import pyarrow as pa
import pyarrow.compute as pc
import pytest

from cycle_hire_table.errors import (
    CommitConflictError,
    CommitRetriesExhaustedError,
    SchemaError,
    SnapshotNotFoundError,
    TableExistsError,
    TableNotFoundError,
)
from cycle_hire_table.table import Table


def ids(data: pa.Table) -> list[str]:
    return sorted(data["trip_id"].to_pylist())


def test_create_load_and_guard_against_overwriting_a_table(table, tmp_path):
    assert Table.load(table.location).metadata.table_uuid == table.metadata.table_uuid
    assert table.read().num_rows == 0
    with pytest.raises(TableExistsError):
        Table.create(table.location)
    with pytest.raises(TableNotFoundError):
        Table.load(tmp_path / "missing")


def test_append_partitions_by_day_and_splits_to_target_file_size(table, trips):
    snapshot = table.append(trips)
    files = table.live_files()
    assert {f.partition for f in files} == {"2026-11-02", "2026-11-03", "2026-11-04"}
    assert max(f.record_count for f in files) <= 100
    assert all(f.path.startswith(f"data/started_date={f.partition}/") for f in files)
    assert snapshot.summary["total_records"] == trips.num_rows == table.read().num_rows
    assert ids(table.read()) == ids(trips)


def test_stats_are_recorded_per_field_id(table, trips):
    table.append(trips)
    f = table.live_files()[0]
    stats = f.column_stats[str(table.schema.by_name("fare_gbp").id)]
    data = pc.min_max(
        trips.filter(pc.equal(pc.cast(pc.cast(trips["started_at"], pa.date32()), pa.string()), f.partition))[
            "fare_gbp"
        ]
    )
    assert data["min"].as_py() <= stats["min"] <= stats["max"] <= data["max"].as_py()
    assert f.column_stats[str(table.schema.by_name("member_id").id)]["nulls"] > 0


@pytest.mark.parametrize(
    "where",
    [
        "started_at >= 2026-11-03T08:00:00 AND started_at < 2026-11-03T09:00:00",
        "started_at > 2026-11-04T23:00:00",
        "started_at <= 2026-11-02T06:30:00",
        "started_at = 2026-11-03T00:00:00",
        "fare_gbp >= 3.3",
        "member_id = M00100 AND duration_s > 600",
    ],
)
def test_pruned_scans_return_exactly_what_a_full_scan_filtered_returns(table, trips, where):
    for start in range(0, trips.num_rows, 37):  # many small files with tight stats
        table.append(trips.slice(start, 37))
    plan = table.scan(where)
    full = table.read()
    expected = full.filter(plan.filter.mask(full))
    assert ids(plan.to_arrow()) == ids(expected)
    if where.startswith("started_at"):
        assert plan.files_scanned < plan.total_files


def test_scan_can_project_columns(table, trips):
    table.append(trips)
    out = table.read("duration_s > 3000", columns=["trip_id", "duration_s"])
    assert out.column_names == ["trip_id", "duration_s"]
    assert pc.min(out["duration_s"]).as_py() > 3000


def test_overwrite_partitions_replaces_only_touched_days_and_is_idempotent(table, trips):
    table.append(trips)
    day = trips.filter(pc.less(trips["started_at"], pa.scalar(datetime(2026, 11, 3), pa.timestamp("us"))))
    corrected = day.set_column(
        day.column_names.index("fare_gbp"), "fare_gbp", pa.array([9.99] * day.num_rows)
    )
    table.overwrite_partitions(corrected)
    table.overwrite_partitions(corrected)
    data = table.read()
    assert data.num_rows == trips.num_rows
    assert set(table.read("started_at < 2026-11-03T00:00:00")["fare_gbp"].to_pylist()) == {9.99}
    assert 9.99 not in table.read("started_at >= 2026-11-03T00:00:00")["fare_gbp"].to_pylist()


def test_overwrite_conflicts_if_partition_changed_concurrently(table, trips):
    table.append(trips)
    first_day = trips.slice(0, 10)
    pending = Table.load(table.location).prepare_overwrite_partitions(first_day)
    Table.load(table.location).append(trips.slice(10, 5))  # same partition, lands first
    with pytest.raises(CommitConflictError, match="changed since"):
        pending.commit()
    assert all((table.location / f.path).exists() is False for f in pending.added)  # cleaned up


def test_delete_rewrites_only_files_containing_matches(table, trips):
    table.append(trips)
    counts = pc.value_counts(trips["member_id"].drop_null()).to_pylist()
    member = max(counts, key=lambda c: (c["counts"], c["values"]))["values"]
    expected = pc.sum(pc.fill_null(pc.equal(trips["member_id"], member), False)).as_py()
    before = {f.path for f in table.live_files()}
    snapshot, deleted = table.delete_where(f"member_id = {member}")
    assert snapshot is not None and snapshot.operation == "delete"
    assert deleted == expected
    assert table.read(f"member_id = {member}").num_rows == 0
    assert table.read().num_rows == trips.num_rows - expected
    assert snapshot.summary["removed_files"] < len(before)
    assert table.delete_where("member_id = NOBODY") == (None, 0)


def test_delete_conflicts_when_matching_rows_are_appended_concurrently(table, trips):
    table.append(trips.slice(0, 200))
    member = trips["member_id"].drop_null()[0].as_py()
    pending = Table.load(table.location).prepare_delete(f"member_id = {member}")
    assert pending is not None
    Table.load(table.location).append(trips.filter(pc.equal(trips["member_id"], member)).slice(0, 1))
    with pytest.raises(CommitConflictError, match="added by another commit"):
        pending.commit()


def test_delete_ignores_unrelated_concurrent_appends(table, trips):
    early = trips.filter(pc.less(trips["started_at"], pa.scalar(datetime(2026, 11, 3), pa.timestamp("us"))))
    late = trips.filter(
        pc.greater_equal(trips["started_at"], pa.scalar(datetime(2026, 11, 4), pa.timestamp("us")))
    )
    table.append(early)
    pending = Table.load(table.location).prepare_delete("started_at < 2026-11-02T08:00:00")
    Table.load(table.location).append(late)  # different partition: cannot match the delete
    pending.commit()
    assert table.read().num_rows == early.num_rows + late.num_rows - pending.details["deleted_records"]


def test_schema_evolution_reads_old_files_by_field_id(table, trips):
    table.append(trips.slice(0, 50))
    files_before = {f.path for f in table.live_files()}
    table.rename_column("duration_s", "duration_seconds")
    table.add_column("bike_type", "string")
    new = (
        trips.slice(50, 20)
        .rename_columns(["duration_seconds" if c == "duration_s" else c for c in trips.column_names])
        .append_column("bike_type", pa.array(["ebike"] * 20))
    )
    table.append(new)
    data = table.read()
    assert data.column_names[-2:] == ["fare_gbp", "bike_type"]
    assert data["duration_seconds"].null_count == 0
    assert data["bike_type"].null_count == 50
    assert files_before <= {f.path for f in table.live_files()}
    assert table.read("duration_seconds > 0").num_rows == 70  # stats looked up by id, not name
    with pytest.raises(SchemaError):
        table.append(trips.slice(0, 1))  # old column name is no longer accepted


def test_time_travel_by_snapshot_and_timestamp_uses_schema_of_the_time(table, trips):
    s1 = table.append(trips.slice(0, 30))
    table.rename_column("duration_s", "duration_seconds")
    s2 = table.append(trips.slice(30, 30).rename_columns({"duration_s": "duration_seconds"}))
    old = table.read(snapshot_id=s1.snapshot_id)
    assert old.num_rows == 30 and "duration_s" in old.column_names
    assert table.read(as_of_ms=s2.timestamp_ms - 1).num_rows == 30
    assert table.read(as_of_ms=s2.timestamp_ms).num_rows == 60
    with pytest.raises(SnapshotNotFoundError):
        table.read(as_of_ms=s1.timestamp_ms - 1)
    with pytest.raises(SnapshotNotFoundError):
        table.read(snapshot_id=999)


def test_rollback_restores_an_earlier_snapshot_and_is_logged(table, trips):
    good = table.append(trips.slice(0, 40))
    table.append(trips.slice(0, 40))  # an accidental replay
    assert table.read().num_rows == 80
    table.rollback_to(good.snapshot_id)
    assert table.read().num_rows == 40
    history = table.history()
    assert [h["operation"] for h in history] == ["append", "append", "rollback"]
    assert history[-1]["is_current"] and history[-1]["snapshot_id"] == good.snapshot_id
    table.append(trips.slice(40, 5))
    assert table.metadata.current_snapshot.parent_id == good.snapshot_id
    with pytest.raises(SnapshotNotFoundError):
        table.rollback_to(42)


def test_concurrent_appends_from_many_handles_all_land(table, trips):
    writers = [Table.load(table.location, target_file_rows=100) for _ in range(6)]
    barrier = threading.Barrier(len(writers))
    chunks = [trips.slice(i * 40, 40) for i in range(18)]

    def work(i: int) -> None:
        barrier.wait()
        for chunk in chunks[i :: len(writers)]:
            writers[i].append(chunk)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(len(writers))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    meta = table.refresh()
    assert table.read().num_rows == 18 * 40
    assert len(meta.snapshots) == 18 and meta.version == 19
    assert len({s.snapshot_id for s in meta.snapshots}) == 18


def test_each_version_can_only_be_published_once(table):
    meta = table.refresh().evolve()
    assert table._publish(meta) is True
    assert Table.load(table.location)._publish(meta) is False
    assert not list(table._metadata_dir.glob(".tmp-*"))


def test_exhausted_retries_raise_and_clean_up_written_files(table, trips, monkeypatch):
    table.max_commit_retries = 2
    monkeypatch.setattr(table, "_publish", lambda meta: False)
    pending = table.prepare_append(trips.slice(0, 10))
    with pytest.raises(CommitRetriesExhaustedError):
        pending.commit()
    assert not any((table.location / f.path).exists() for f in pending.added)
    assert not list((table.location / "metadata").glob("snap-*"))


def test_metadata_is_plain_json_with_snapshot_log(table, trips):
    table.append(trips.slice(0, 5))
    doc = json.loads((table.location / "metadata" / "v00002.metadata.json").read_text())
    assert doc["current_snapshot_id"] == 1
    assert doc["snapshot_log"][0]["snapshot_id"] == 1
    assert doc["snapshots"][0]["summary"]["added_records"] == 5


def test_timestamps_stay_monotonic_even_if_the_clock_goes_backwards(tmp_path, trips):
    times = iter([5_000, 4_000, 3_000, 2_000])
    table = Table.create(tmp_path / "t", clock=lambda: next(times))
    a = table.append(trips.slice(0, 1))
    b = table.append(trips.slice(1, 1))
    assert b.timestamp_ms > a.timestamp_ms > 5_000 - 1
    assert timedelta(milliseconds=b.timestamp_ms - a.timestamp_ms) >= timedelta(milliseconds=1)

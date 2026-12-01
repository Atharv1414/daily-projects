import os
import time

import pytest

from cycle_hire_table.errors import CommitConflictError, SnapshotNotFoundError
from cycle_hire_table.maintenance import compact, expire_snapshots, prepare_compaction, remove_orphan_files
from cycle_hire_table.pipeline import fingerprint
from cycle_hire_table.table import Table


def load_in_small_batches(table, trips, size=20):
    for start in range(0, trips.num_rows, size):
        table.append(trips.slice(start, size))


def test_compaction_bin_packs_small_files_without_changing_content(table, trips):
    load_in_small_batches(table, trips)
    before_files = len(table.live_files())
    before = fingerprint(table.read())
    result = compact(table)
    assert result is not None and result.partitions_rewritten == 3
    files = table.live_files()
    assert len(files) < before_files / 4
    assert fingerprint(table.read()) == before
    assert table.metadata.current_snapshot.operation == "replace"
    assert compact(table) is None  # nothing left to do


def test_compaction_survives_concurrent_appends(table, trips):
    load_in_small_batches(table, trips.slice(0, 200))
    pending = prepare_compaction(Table.load(table.location, target_file_rows=100))
    Table.load(table.location).append(trips.slice(200, 30))
    pending.commit()
    assert table.read().num_rows == 230


def test_two_compactions_of_the_same_files_conflict(table, trips):
    load_in_small_batches(table, trips)
    first = prepare_compaction(Table.load(table.location, target_file_rows=100))
    second = prepare_compaction(Table.load(table.location, target_file_rows=100))
    first.commit()
    with pytest.raises(CommitConflictError):
        second.commit()
    assert table.read().num_rows == trips.num_rows


def test_expiry_deletes_only_files_no_retained_snapshot_needs(table, trips):
    load_in_small_batches(table, trips.slice(0, 100))
    first_snapshot = table.metadata.snapshots[0].snapshot_id
    compact(table)
    live = {f.path for f in table.live_files()}
    result = expire_snapshots(table, retain_last=1)
    assert result.snapshots_expired == 5  # 5 appends; only the compaction snapshot is kept
    assert len(table.metadata.snapshots) == 1
    on_disk = {p.relative_to(table.location).as_posix() for p in (table.location / "data").rglob("*.parquet")}
    assert on_disk == live
    assert result.data_files_deleted == 5 and result.manifests_deleted == result.snapshots_expired
    assert table.read().num_rows == 100
    with pytest.raises(SnapshotNotFoundError):
        table.read(snapshot_id=first_snapshot)
    assert expire_snapshots(table).snapshots_expired == 0


def test_expiry_honours_retain_last_and_age(table, trips):
    load_in_small_batches(table, trips.slice(0, 100))  # 5 snapshots, clock ticks 1s each
    snaps = table.metadata.snapshots
    result = expire_snapshots(table, retain_last=1, older_than_ms=snaps[2].timestamp_ms)
    assert result.snapshots_expired == 2
    assert [s.snapshot_id for s in table.metadata.snapshots] == [3, 4, 5]
    assert table.read(snapshot_id=3).num_rows == 60
    with pytest.raises(ValueError):
        expire_snapshots(table, retain_last=0)


def test_orphan_cleanup_respects_age_and_keeps_referenced_files(table, trips):
    table.append(trips.slice(0, 50))
    orphan = table.write_data_files(trips.slice(50, 10))[0]
    assert remove_orphan_files(table) == []  # too young: might be an in-flight write
    old = time.time() - 7200
    os.utime(table.location / orphan.path, (old, old))
    assert remove_orphan_files(table) == [orphan.path]
    assert table.read().num_rows == 50

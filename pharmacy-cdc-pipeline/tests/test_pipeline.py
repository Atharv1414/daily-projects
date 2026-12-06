from __future__ import annotations

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pharmacy_cdc_pipeline import marts
from pharmacy_cdc_pipeline.config import Settings
from pharmacy_cdc_pipeline.log import ChaosSettings, ChaoticTransport
from pharmacy_cdc_pipeline.pipeline import ReplicationPipeline
from pharmacy_cdc_pipeline.reconcile import reconcile_all, reconcile_table
from pharmacy_cdc_pipeline.source import SourceDatabase
from pharmacy_cdc_pipeline.warehouse import Warehouse
from pharmacy_cdc_pipeline.workload import Workload


def small_settings(chunk: int = 50) -> Settings:
    s = Settings()
    s.chunk_size = chunk
    s.poll_size = 300
    s.apply_batch = 200
    return s


def all_match(source: SourceDatabase, warehouse: Warehouse) -> bool:
    return all(r.ok for r in reconcile_all(source, warehouse))


def test_bootstrap_snapshots_a_source_whose_log_was_purged(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    assert pipeline.stats.snapshot_rows == sum(
        trading.source.count(t) for t in ("pharmacy", "patient", "prescription", "rx_item", "stock")
    )
    assert all_match(trading.source, warehouse)


def test_streaming_after_snapshot_keeps_the_warehouse_in_step(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    trading.run(400)
    pipeline.sync()
    assert pipeline.lag == 0
    assert all_match(trading.source, warehouse)


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    during_read=st.integers(min_value=0, max_value=8),
    between=st.integers(min_value=0, max_value=25),
    chunk=st.sampled_from([7, 40, 300]),
    seed=st.integers(min_value=0, max_value=1_000),
)
def test_snapshot_is_correct_whatever_writes_race_it(
    during_read: int, between: int, chunk: int, seed: int
) -> None:
    """DBLog property: writes before, during and after each chunk's SELECT never corrupt it."""
    source = SourceDatabase()
    workload = Workload(source, seed=seed)
    workload.seed_reference_data(patients=120)
    workload.run(150)
    source.purge_log(source.max_lsn() + 1)
    warehouse = Warehouse()
    s = small_settings(chunk)
    s.on_chunk_read = lambda: workload.run(during_read)
    pipeline = ReplicationPipeline(source, warehouse, s, clock=lambda: workload.clock)
    pipeline.bootstrap(between_chunks=lambda: workload.run(between))
    pipeline.sync()
    assert all_match(source, warehouse)


def test_a_duplicating_reordering_transport_changes_nothing(
    trading: Workload, warehouse: Warehouse
) -> None:
    transport = ChaoticTransport(ChaosSettings(duplicate_rate=0.3, swap_rate=0.5, max_batch=40))
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings(), transport)
    pipeline.bootstrap(between_chunks=lambda: trading.run(5))
    trading.run(300)
    pipeline.sync()
    assert pipeline.buffer.duplicates > 0 and pipeline.buffer.out_of_order > 0
    assert all_match(trading.source, warehouse)


def test_a_crash_mid_sync_resumes_from_the_checkpoint(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    trading.run(500)
    real = warehouse.apply
    calls = {"n": 0}

    def crash(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 4:
            raise RuntimeError("killed")
        return real(*args, **kwargs)

    warehouse.apply = crash  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        pipeline.sync()
    warehouse.apply = real  # type: ignore[method-assign]
    checkpoint = warehouse.checkpoint()
    assert checkpoint is not None and checkpoint < trading.source.max_lsn()

    restarted = ReplicationPipeline(trading.source, warehouse, small_settings())
    restarted.sync()
    assert all_match(trading.source, warehouse)
    assert (
        warehouse.query("SELECT count(*) FROM bronze_changes")[0][0]
        == warehouse.query("SELECT count(DISTINCT lsn) FROM bronze_changes")[0][0]
    )


def test_crash_during_snapshot_resumes_from_the_last_finished_chunk(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings(chunk=60))
    pipeline.start_from_log_end()
    real = warehouse.apply
    calls = {"n": 0}

    def crash(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 3:
            raise RuntimeError("killed")
        return real(*args, **kwargs)

    warehouse.apply = crash  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        pipeline.snapshot_table("patient")
    warehouse.apply = real  # type: ignore[method-assign]
    last_key, done = warehouse.snapshot_progress("patient")
    assert last_key is not None and not done

    restarted = ReplicationPipeline(trading.source, warehouse, small_settings(chunk=60))
    restarted.bootstrap()
    assert all_match(trading.source, warehouse)


def test_online_column_addition_flows_through(trading: Workload, warehouse: Warehouse) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    trading.source.add_column("patient", "exemption_code", "TEXT", trading.tick())
    trading.with_exemptions = True
    trading.run(300)
    pipeline.sync()
    assert pipeline.stats.schema_changes == 1
    assert (
        warehouse.query("SELECT count(*) FROM silver_patient WHERE exemption_code IS NOT NULL")[0][
            0
        ]
        > 0
    )
    assert all_match(trading.source, warehouse)


def test_type_change_halts_quarantines_then_resnapshot_recovers(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    columns = {**trading.source.columns("stock"), "on_hand": "TEXT"}
    trading.source.announce_schema("stock", columns, trading.tick())
    trading.run(200)
    pipeline.sync()
    assert "stock" in warehouse.halted()
    assert warehouse.query("SELECT count(*) FROM quarantine WHERE tbl = 'stock'")[0][0] > 0
    assert not reconcile_table(trading.source, warehouse, "stock").ok
    assert all_match(trading.source, warehouse)  # halted tables are left out

    pipeline.resnapshot("stock")
    pipeline.sync()
    assert "stock" not in warehouse.halted()
    assert reconcile_table(trading.source, warehouse, "stock").ok


def test_unannounced_columns_halt_the_table(trading: Workload, warehouse: Warehouse) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    # A column added without a schema event (e.g. someone edited the triggers by hand).
    trading.source.conn.execute("ALTER TABLE pharmacy ADD COLUMN phone TEXT")
    trading.source._install_triggers("pharmacy")
    with trading.source.transaction(trading.tick()) as conn:
        conn.execute("UPDATE pharmacy SET phone = '0161 496 0000' WHERE pharmacy_id = 1")
    pipeline.sync()
    assert "pharmacy" in warehouse.halted()
    assert "not in the registered schema" in warehouse.halted()["pharmacy"]


def test_quality_issues_are_recorded_but_rows_still_replicate(
    trading: Workload, warehouse: Warehouse
) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    with trading.source.transaction(trading.tick()) as conn:
        conn.execute(
            "INSERT INTO patient (patient_id, nhs_number, full_name) "
            "VALUES (90001, '1234567890', 'X Y')"
        )
        conn.execute(
            "UPDATE prescription SET status = 'received' WHERE status = 'collected' "
            "AND rx_id = (SELECT min(rx_id) FROM prescription WHERE status = 'collected')"
        )
    pipeline.sync()
    rules = dict(warehouse.query("SELECT rule, count(*) FROM dq_issues GROUP BY rule"))
    assert rules.get("valid_nhs_number", 0) >= 1
    assert rules.get("status_flow", 0) == 1
    assert warehouse.query("SELECT count(*) FROM silver_patient WHERE patient_id = 90001") == [(1,)]


def test_reconciliation_finds_tampered_rows(trading: Workload, warehouse: Warehouse) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    warehouse.con.execute(
        "UPDATE silver_prescription SET status = 'lost' WHERE rx_id = "
        "(SELECT min(rx_id) FROM silver_prescription)"
    )
    warehouse.con.execute(
        "DELETE FROM silver_rx_item WHERE item_id = (SELECT max(item_id) FROM silver_rx_item)"
    )
    rx = reconcile_table(trading.source, warehouse, "prescription")
    items = reconcile_table(trading.source, warehouse, "rx_item")
    assert len(rx.different) == 1 and rx.buckets_differing == 1
    assert len(items.missing) == 1 and not items.extra


def test_gold_marts_build_on_replicated_data(trading: Workload, warehouse: Warehouse) -> None:
    pipeline = ReplicationPipeline(trading.source, warehouse, small_settings())
    pipeline.bootstrap()
    trading.run(300)
    pipeline.sync()
    names = marts.build(warehouse)
    assert "mart_turnaround" in names
    assert warehouse.query("SELECT min(median_hours) >= 0 FROM mart_turnaround") == [(True,)]
    owed = warehouse.query("SELECT sum(owed_items) FROM mart_owings")[0][0]
    direct = trading.source.conn.execute("SELECT count(*) FROM rx_item WHERE owing > 0").fetchone()[
        0
    ]
    assert owed == direct

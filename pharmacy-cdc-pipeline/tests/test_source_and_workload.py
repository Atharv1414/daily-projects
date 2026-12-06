from __future__ import annotations

import json

import pytest

from pharmacy_cdc_pipeline.model import TABLES
from pharmacy_cdc_pipeline.source import SourceDatabase
from pharmacy_cdc_pipeline.workload import Workload, is_valid_nhs_number, nhs_check_digit

from .conftest import T0


@pytest.mark.parametrize(
    ("number", "valid"),
    [
        ("9434765919", True),  # the NHS's published example
        ("9434765918", False),  # wrong check digit
        ("943476591", False),  # too short
        ("94347659AB", False),  # not digits
        (None, False),
    ],
)
def test_nhs_number_modulus_11(number: str | None, valid: bool) -> None:
    assert is_valid_nhs_number(number) is valid


def test_check_digit_of_ten_means_no_valid_number_exists() -> None:
    # 6 x 2 = 12, and 12 mod 11 = 1, so the check digit would be 10: no such NHS number.
    assert nhs_check_digit("000000006") is None
    assert nhs_check_digit("000000005") == 1


def test_triggers_capture_images_and_commit_markers(source: SourceDatabase) -> None:
    with source.transaction(T0) as conn:
        conn.execute("INSERT INTO pharmacy VALUES (1, 'F0001', 'Test', 'Wales')")
        conn.execute("UPDATE pharmacy SET region = 'Scotland' WHERE pharmacy_id = 1")
    with source.transaction(T0) as conn:
        conn.execute("DELETE FROM pharmacy WHERE pharmacy_id = 1")
    rows = source.read_log(0, 100)
    assert [r["op"] for r in rows] == ["I", "U", "C", "D", "C"]
    update = rows[1]
    assert json.loads(update["before"])["region"] == "Wales"
    assert json.loads(update["after"])["region"] == "Scotland"
    assert json.loads(rows[3]["pk"]) == [1]
    assert rows[0]["txid"] == rows[2]["txid"] != rows[3]["txid"]


def test_rolled_back_transactions_leave_no_trace(source: SourceDatabase) -> None:
    with pytest.raises(RuntimeError), source.transaction(T0) as conn:
        conn.execute("INSERT INTO pharmacy VALUES (1, 'F0001', 'Test', 'Wales')")
        raise RuntimeError("boom")
    assert source.read_log(0, 10) == []
    assert source.count("pharmacy") == 0


def test_add_column_rewrites_triggers_and_logs_ddl(source: SourceDatabase) -> None:
    source.add_column("patient", "exemption_code", "TEXT", T0)
    with source.transaction(T0) as conn:
        conn.execute(
            "INSERT INTO patient (patient_id, nhs_number, full_name, exemption_code) "
            "VALUES (1, '9434765919', 'A Person', 'F')"
        )
    ops = [(r["op"], r["tbl"]) for r in source.read_log(0, 10)]
    assert ops[0] == ("S", "patient")
    insert = [r for r in source.read_log(0, 10) if r["op"] == "I"][0]
    assert json.loads(insert["after"])["exemption_code"] == "F"


def test_select_chunk_pages_composite_keys_in_order(source: SourceDatabase) -> None:
    Workload(source).seed_reference_data(patients=10)
    spec = TABLES["stock"]
    first = source.select_chunk(spec, None, 20)
    second = source.select_chunk(spec, (first[-1]["pharmacy_id"], first[-1]["drug_code"]), 20)
    keys = [(r["pharmacy_id"], r["drug_code"]) for r in first + second]
    assert keys == sorted(keys) and len(set(keys)) == 40


def test_workload_is_deterministic() -> None:
    logs = []
    for _ in range(2):
        db = SourceDatabase()
        w = Workload(db, seed=99)
        w.seed_reference_data(patients=50)
        w.run(200)
        logs.append([(r["op"], r["tbl"], r["after"]) for r in db.read_log(0, 100_000)])
    assert logs[0] == logs[1]


def test_workload_keeps_stock_and_items_consistent(trading: Workload) -> None:
    source = trading.source
    bad = source.conn.execute(
        "SELECT count(*) FROM rx_item WHERE owing < 0 OR owing > quantity"
    ).fetchone()[0]
    negative = source.conn.execute("SELECT count(*) FROM stock WHERE on_hand < 0").fetchone()[0]
    assert bad == 0 and negative == 0
    assert trading.stats.rolled_back > 0

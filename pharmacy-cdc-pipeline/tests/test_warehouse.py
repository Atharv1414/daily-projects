from __future__ import annotations

from datetime import timedelta

import pytest

from pharmacy_cdc_pipeline.model import ChangeEvent, IncompatibleSchemaError, Op
from pharmacy_cdc_pipeline.warehouse import Warehouse

from .conftest import T0


def patient(lsn: int, op: Op, postcode: str | None = "M14 6PR", minutes: int = 0) -> ChangeEvent:
    image = {
        "patient_id": 1,
        "nhs_number": "9434765919",
        "full_name": "Amira Patel",
        "postcode": postcode,
        "date_of_birth": "1984-03-02",
    }
    after = None if op is Op.DELETE else image
    before = image if op in (Op.UPDATE, Op.DELETE) else None
    return ChangeEvent(
        lsn, lsn - 1, lsn, "patient", op, (1,), before, after, T0 + timedelta(minutes=minutes)
    )


def silver(wh: Warehouse) -> list[tuple]:
    return wh.query("SELECT postcode, _lsn, _deleted FROM silver_patient")


def test_applying_the_same_batch_twice_changes_nothing(warehouse: Warehouse) -> None:
    batch = [patient(1, Op.INSERT), patient(2, Op.UPDATE, "LS6 1BX", 5)]
    warehouse.apply(batch, 2)
    first = (
        silver(warehouse),
        warehouse.query("SELECT count(*) FROM hist_patient"),
        warehouse.query("SELECT count(*) FROM bronze_changes"),
    )
    warehouse.apply(batch, 2)
    second = (
        silver(warehouse),
        warehouse.query("SELECT count(*) FROM hist_patient"),
        warehouse.query("SELECT count(*) FROM bronze_changes"),
    )
    assert first == second
    assert silver(warehouse) == [("LS6 1BX", 2, False)]


def test_an_older_event_never_overwrites_a_newer_one(warehouse: Warehouse) -> None:
    warehouse.apply([patient(5, Op.UPDATE, "EH8 9YL", 10)], 5)
    warehouse.apply([patient(3, Op.UPDATE, "M14 6PR", 2)], 5)
    assert silver(warehouse) == [("EH8 9YL", 5, False)]


def test_history_is_a_gap_free_scd2_chain(warehouse: Warehouse) -> None:
    warehouse.apply([patient(1, Op.INSERT), patient(2, Op.UPDATE, "LS6 1BX", 30)], 2)
    warehouse.apply([patient(3, Op.UPDATE, "B29 6BD", 90)], 3)
    rows = warehouse.query(
        "SELECT postcode, valid_from, valid_to, is_current FROM hist_patient ORDER BY _lsn"
    )
    assert [r[0] for r in rows] == ["M14 6PR", "LS6 1BX", "B29 6BD"]
    assert rows[0][2] == rows[1][1] and rows[1][2] == rows[2][1]
    assert [r[3] for r in rows] == [False, False, True]


def test_erasure_removes_personal_data_everywhere(warehouse: Warehouse) -> None:
    warehouse.apply([patient(1, Op.INSERT), patient(2, Op.UPDATE, "LS6 1BX", 5)], 2)
    warehouse.apply([patient(3, Op.DELETE, minutes=9)], 3)
    assert warehouse.query(
        "SELECT nhs_number, full_name, postcode, _deleted FROM silver_patient"
    ) == [(None, None, None, True)]
    assert warehouse.query(
        "SELECT count(*) FROM hist_patient WHERE nhs_number IS NOT NULL OR full_name IS NOT NULL"
    ) == [(0,)]
    assert warehouse.query(
        "SELECT count(*) FROM bronze_changes WHERE tbl = 'patient' AND NOT redacted"
    ) == [(0,)]
    assert warehouse.query("SELECT count(*) FROM hist_patient WHERE is_current") == [(0,)]


def test_a_failed_batch_leaves_data_and_checkpoint_untouched(warehouse: Warehouse) -> None:
    warehouse.apply([patient(1, Op.INSERT)], 1)
    broken = ChangeEvent(
        2, 1, 2, "patient", Op.UPDATE, (1,), None, {"patient_id": "not-a-number"}, T0
    )
    with pytest.raises(Exception, match="Conversion|convert|cast"):
        warehouse.apply([broken], 2)
    assert warehouse.checkpoint() == 1
    assert warehouse.query("SELECT count(*) FROM bronze_changes") == [(1,)]


def test_adding_a_column_evolves_silver_and_history(warehouse: Warehouse) -> None:
    columns = {**warehouse.schemas["patient"], "exemption_code": "TEXT"}
    ddl = ChangeEvent(1, 0, 1, "patient", Op.SCHEMA, (), None, {"columns": columns}, T0)
    change = warehouse.evolve_schema(ddl)
    assert change.added == {"exemption_code": "TEXT"}
    event = patient(2, Op.INSERT)
    event.after["exemption_code"] = "F"  # type: ignore[index]
    warehouse.apply([event], 2)
    assert warehouse.query("SELECT exemption_code FROM silver_patient") == [("F",)]
    assert warehouse.query("SELECT max(version) FROM _schema_versions WHERE tbl = 'patient'") == [
        (2,)
    ]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"on_hand": "TEXT"}, "type change"),
        ({"drop": "pharmacy_id"}, "key column"),
    ],
)
def test_incompatible_schema_changes_are_refused(
    warehouse: Warehouse, change: dict[str, str], message: str
) -> None:
    columns = dict(warehouse.schemas["stock"])
    if "drop" in change:
        columns.pop(change["drop"])
    else:
        columns.update(change)
    ddl = ChangeEvent(1, 0, 1, "stock", Op.SCHEMA, (), None, {"columns": columns}, T0)
    with pytest.raises(IncompatibleSchemaError, match=message):
        warehouse.evolve_schema(ddl)


def test_snapshot_rows_only_seed_history_for_unknown_keys(warehouse: Warehouse) -> None:
    warehouse.apply([patient(1, Op.INSERT)], 1)
    read = ChangeEvent(
        9,
        9,
        9,
        "patient",
        Op.READ,
        (1,),
        None,
        {**patient(1, Op.INSERT).after, "postcode": "CB2 1TN"},
        T0,
    )  # type: ignore[dict-item]
    warehouse.apply([read], 9)
    assert silver(warehouse) == [("CB2 1TN", 9, False)]
    assert warehouse.query("SELECT count(*) FROM hist_patient") == [(1,)]

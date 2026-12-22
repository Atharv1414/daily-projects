from datetime import date

import pandas as pd

from bus_ticket_elt.contract import detect_drift, infer_type
from bus_ticket_elt.validation import validate_rows


def _row(**kw):
    base = {
        "ticket_id": "T1",
        "sold_at": "2026-12-01T08:15:00",
        "depot": "ABB",
        "route_id": "A1",
        "board_stop": "ABB001",
        "alight_stop": "ABB002",
        "ticket_type": "single",
        "fare_pence": "250",
        "payment_method": "cash",
    }
    base.update(kw)
    return base


def test_infer_type_tolerates_a_few_bad_values():
    assert infer_type(pd.Series(["1"] * 99 + ["x"])) == "integer"
    assert infer_type(pd.Series(["1.50", "2.00"])) == "decimal"
    assert infer_type(pd.Series(["2026-12-01T08:00:00"])) == "timestamp"
    assert infer_type(pd.Series(["", ""])) == "string"


def test_additive_column_is_not_breaking():
    report = detect_drift(pd.DataFrame([_row(device_id="ETM-1")]))
    assert report.added == ["device_id"]
    assert not report.is_breaking


def test_renamed_fare_column_is_breaking():
    row = _row()
    row["fare_gbp"] = "2.50"
    del row["fare_pence"]
    report = detect_drift(pd.DataFrame([row]))
    assert report.is_breaking
    assert {(c.change_type, c.column) for c in report.changes} == {
        ("removed", "fare_pence"),
        ("added", "fare_gbp"),
    }


def test_retyped_column_is_breaking():
    report = detect_drift(pd.DataFrame([_row(fare_pence="2.50")]))
    assert [c.change_type for c in report.changes] == ["type_changed"]


def test_validation_rejects_each_rule_with_reason():
    rows = [
        _row(ticket_id="T1"),
        _row(ticket_id=""),
        _row(ticket_id="T3", fare_pence="-250"),
        _row(ticket_id="T4", ticket_type="family"),
        _row(ticket_id="T5", sold_at="2026-12-04T09:00:00"),
        _row(ticket_id="T6", payment_method="voucher"),
        _row(ticket_id="T7", depot="HAL"),
        _row(ticket_id="T1"),
        _row(ticket_id="T9", sold_at="not a date"),
    ]
    result = validate_rows(pd.DataFrame(rows), date(2026, 12, 1), "ABB")
    assert result.clean["ticket_id"].tolist() == ["T1"]
    assert result.clean["fare_pence"].dtype == "int64"
    assert result.rejects["reason"].tolist() == [
        "missing ticket_id",
        "negative fare",
        "unknown ticket_type",
        "sold_at outside file date",
        "unknown payment_method",
        "depot does not match file",
        "duplicate ticket_id in file",
        "unparseable sold_at",
    ]
    assert result.rejects["row_number"].tolist() == [3, 4, 5, 6, 7, 8, 9, 10]

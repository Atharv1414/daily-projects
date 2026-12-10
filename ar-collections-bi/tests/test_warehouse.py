"""Warehouse tests, including a hand-made ledger whose KPIs are calculated by hand."""

from __future__ import annotations

from datetime import date

import duckdb
import pandas as pd
import pytest

from ar_collections_bi.data_generator import (
    Ledger,
    build_dim_ageing_bucket,
    build_dim_collector,
    build_dim_date,
)
from ar_collections_bi.warehouse import build, connect, create_model


@pytest.fixture()
def handmade() -> duckdb.DuckDBPyConnection:
    """One customer on 30-day terms, three invoices, Q1 2025.

    I1 £1,000 on 10 Jan (due 9 Feb): £600 paid 5 Feb, £400 paid 15 Mar.
    I2 £500 on 20 Feb (due 22 Mar): unpaid.  I3 £300 on 25 Mar (due 24 Apr): unpaid.
    """
    customer = pd.DataFrame(
        {
            "customer_key": [1],
            "account_code": ["HTS00001"],
            "customer_name": ["Test Builders"],
            "segment": ["Contractor"],
            "region": ["North"],
            "payment_terms_days": [30],
            "credit_limit": [700.0],
            "risk_band": ["B"],
            "collector_key": [1],
        }
    )
    invoices = pd.DataFrame(
        {
            "invoice_key": [1, 2, 3],
            "invoice_no": ["I1", "I2", "I3"],
            "customer_key": [1, 1, 1],
            "invoice_date": [date(2025, 1, 10), date(2025, 2, 20), date(2025, 3, 25)],
            "amount": [1000.0, 500.0, 300.0],
            "due_date": [date(2025, 2, 9), date(2025, 3, 22), date(2025, 4, 24)],
            "is_disputed": [False, True, False],
            "dispute_reason": [None, "Short delivery", None],
            "written_off_amount": [0.0, 0.0, 0.0],
            "written_off_date": [None, None, None],
        }
    )
    payments = pd.DataFrame(
        {
            "payment_key": [1, 2],
            "invoice_key": [1, 1],
            "customer_key": [1, 1],
            "payment_date": [date(2025, 2, 5), date(2025, 3, 15)],
            "amount": [600.0, 400.0],
            "payment_method": ["BACS", "BACS"],
        }
    )
    ledger = Ledger(
        {
            "etl_batch": pd.DataFrame(
                {
                    "batch_id": [1],
                    "seed": [0],
                    "report_start": [date(2025, 1, 1)],
                    "as_of_date": [date(2025, 3, 31)],
                }
            ),
            "dim_date": build_dim_date(date(2025, 1, 1), date(2025, 6, 30)),
            "dim_ageing_bucket": build_dim_ageing_bucket(),
            "dim_collector": build_dim_collector(),
            "dim_customer": customer,
            "fact_invoice": invoices,
            "fact_payment": payments,
        }
    )
    con = duckdb.connect()
    create_model(con, ledger)
    yield con
    con.close()


def test_snapshot_ages_each_open_invoice(handmade):
    rows = handmade.execute(
        "SELECT snapshot_date, invoice_key, bucket_label, CAST(balance AS DOUBLE) "
        "FROM fact_ar_snapshot JOIN dim_ageing_bucket USING (bucket_key) ORDER BY 1, 2"
    ).fetchall()
    assert rows == [
        (date(2025, 1, 31), 1, "Current", 1000.0),
        (date(2025, 2, 28), 1, "1-30", 400.0),
        (date(2025, 2, 28), 2, "Current", 500.0),
        (date(2025, 3, 31), 2, "1-30", 500.0),
        (date(2025, 3, 31), 3, "Current", 300.0),
    ]


def test_kpis_match_hand_calculation(handmade):
    march = (
        handmade.execute(
            "SELECT * FROM v_ar_kpi_monthly WHERE dimension = 'All' AND month_end = DATE '2025-03-31'"
        )
        .df()
        .iloc[0]
    )
    assert march["opening_ar"] == 900.0
    assert march["collected"] == 400.0
    assert march["closing_ar"] == 800.0
    # 3-month sales £1,800 over 90 days (1 Jan - 31 Mar).
    assert march["dso_days"] == pytest.approx(40.0)
    assert march["best_possible_dso_days"] == pytest.approx(15.0)
    assert march["avg_days_delinquent"] == pytest.approx(25.0)
    # CEI = (900 + 300 - 800) / (900 + 300 - 300) = 44.4%
    assert march["cei_pct"] == pytest.approx(44.4)
    assert march["overdue_pct"] == pytest.approx(62.5)
    assert march["disputed_pct"] == pytest.approx(62.5)


def test_dso_is_null_until_three_months_of_sales(handmade):
    dso = handmade.execute(
        "SELECT dso_days FROM v_ar_kpi_monthly WHERE dimension = 'All' ORDER BY month_end"
    ).fetchall()
    assert [r[0] for r in dso] == [None, None, 40.0]


def test_invoice_lifecycle_settlement(handmade):
    df = handmade.execute("SELECT * FROM v_invoice_lifecycle ORDER BY invoice_key").df()
    assert df.loc[0, "settled_date"].date() == date(2025, 3, 15)
    assert df.loc[0, "days_late"] == 34
    assert df.loc[0, "payment_count"] == 2
    assert not df.loc[0, "paid_on_time"]
    assert df["status"].tolist() == ["Paid", "Overdue", "Open"]


def test_customer_risk_worklist_rules(handmade):
    row = handmade.execute("SELECT * FROM v_customer_risk").df().iloc[0]
    assert row["balance"] == 800.0
    assert row["over_credit_limit"]
    assert row["credit_utilisation_pct"] == pytest.approx(114.3)
    assert row["next_action"] == "Credit hold until overdue cleared"
    assert row["cumulative_overdue_share_pct"] == 100.0


def test_foreign_keys_reject_orphan_payment(handmade):
    with pytest.raises(duckdb.ConstraintException):
        handmade.execute(
            "INSERT INTO fact_payment VALUES (99, 999, 1, DATE '2025-03-01', 10, 'BACS')"
        ).fetchall()


def test_check_constraint_rejects_inconsistent_dispute(handmade):
    with pytest.raises(duckdb.ConstraintException):
        handmade.execute(
            "INSERT INTO fact_invoice VALUES (9, 'I9', 1, DATE '2025-03-01', 10, DATE '2025-03-31', "
            "TRUE, NULL, 0, NULL)"
        ).fetchall()


def test_full_model_row_counts(con):
    counts = dict(
        con.execute(
            "SELECT 'customers', COUNT(*) FROM dim_customer UNION ALL "
            "SELECT 'customer_months', COUNT(*) FROM fact_ar_customer_month"
        ).fetchall()
    )
    months = con.execute("SELECT COUNT(DISTINCT month_end) FROM fact_ar_customer_month").fetchall()[0][0]
    assert counts["customer_months"] == counts["customers"] * months


def test_build_writes_file_and_connect_reads_it(tmp_path):
    db = tmp_path / "wh" / "ar.duckdb"
    result = build(db, seed=3, n_customers=25)
    assert db.exists() and result.row_counts["fact_invoice"] > 0
    with connect(db) as c:
        assert c.execute("SELECT COUNT(*) FROM dim_customer").fetchall()[0][0] == 25


def test_connect_missing_file_has_helpful_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="ar-bi build"):
        connect(tmp_path / "missing.duckdb")

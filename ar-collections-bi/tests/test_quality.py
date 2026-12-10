"""Quality checks pass on a clean build and catch deliberately broken data."""

from __future__ import annotations

from ar_collections_bi.quality import SQL_CHECKS, run_checks


def _by_name(results):
    return {r.name: r for r in results}


def test_all_checks_pass_on_clean_build(con):
    results = run_checks(con)
    assert len(results) == len(SQL_CHECKS) + 1
    assert all(r.passed for r in results), [r for r in results if not r.passed]


def test_overpayment_is_caught(tiny_con):
    tiny_con.execute(
        "UPDATE fact_payment SET amount = amount + 1000 "
        "WHERE payment_key = (SELECT MIN(payment_key) FROM fact_payment)"
    ).fetchall()
    results = _by_name(run_checks(tiny_con))
    assert not results["No invoice is paid more than its amount"].passed


def test_payment_before_invoice_is_caught(tiny_con):
    tiny_con.execute(
        "UPDATE fact_payment SET payment_date = DATE '2024-07-01' "
        "WHERE payment_key = (SELECT MAX(payment_key) FROM fact_payment)"
    ).fetchall()
    results = _by_name(run_checks(tiny_con))
    assert not results["No payment before its invoice date"].passed


def test_wrong_due_date_is_caught(tiny_con):
    # Pick an unpaid invoice: DuckDB cannot update a row that another table references.
    tiny_con.execute(
        "UPDATE fact_invoice SET due_date = due_date + 5 WHERE invoice_key = "
        "(SELECT MAX(invoice_key) FROM fact_invoice "
        "WHERE invoice_key NOT IN (SELECT invoice_key FROM fact_payment))"
    ).fetchall()
    assert not _by_name(run_checks(tiny_con))["Due date equals invoice date plus customer terms"].passed

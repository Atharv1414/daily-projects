"""Data quality and reconciliation checks, run after every build.

Each SQL check returns the number of offending rows, so ``0`` means pass. One check recomputes
the latest AR balance in pandas, independently of the SQL marts, and compares the totals.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb

SQL_CHECKS: dict[str, str] = {
    "No invoice is paid more than its amount": """
        SELECT COUNT(*) FROM (
            SELECT i.invoice_key
            FROM fact_invoice AS i JOIN fact_payment AS p USING (invoice_key)
            GROUP BY i.invoice_key, i.amount, i.written_off_amount
            HAVING SUM(p.amount) + i.written_off_amount > i.amount + 0.005
        )""",
    "No payment before its invoice date": """
        SELECT COUNT(*) FROM fact_payment AS p JOIN fact_invoice AS i USING (invoice_key)
        WHERE p.payment_date < i.invoice_date""",
    "Payment customer matches invoice customer": """
        SELECT COUNT(*) FROM fact_payment AS p JOIN fact_invoice AS i USING (invoice_key)
        WHERE p.customer_key <> i.customer_key""",
    "Due date equals invoice date plus customer terms": """
        SELECT COUNT(*) FROM fact_invoice AS i JOIN dim_customer AS c USING (customer_key)
        WHERE i.due_date <> i.invoice_date + c.payment_terms_days""",
    "No transaction after the as-of date": """
        SELECT (SELECT COUNT(*) FROM fact_payment WHERE payment_date > (SELECT as_of_date FROM etl_batch))
             + (SELECT COUNT(*) FROM fact_invoice WHERE invoice_date > (SELECT as_of_date FROM etl_batch))""",
    "Ageing buckets do not overlap": """
        SELECT COUNT(*) FROM dim_ageing_bucket AS a JOIN dim_ageing_bucket AS b
            ON a.bucket_key < b.bucket_key
           AND a.min_days_past_due <= b.max_days_past_due
           AND b.min_days_past_due <= a.max_days_past_due""",
    "AR roll-forward: opening + invoiced - collected - written off = closing": """
        SELECT COUNT(*) FROM v_ar_kpi_monthly
        WHERE ABS(opening_ar + invoiced - collected - written_off - closing_ar) > 0.01""",
    "Every slice sums to the business total": """
        SELECT COUNT(*) FROM (
            SELECT month_end, dimension, SUM(closing_ar) AS total
            FROM v_ar_kpi_monthly WHERE dimension <> 'All' GROUP BY ALL
        ) AS s
        JOIN v_ar_kpi_monthly AS a ON a.month_end = s.month_end AND a.dimension = 'All'
        WHERE ABS(s.total - a.closing_ar) > 0.01""",
    "Ageing buckets sum to closing AR": """
        SELECT COUNT(*) FROM (
            SELECT month_end, dimension, member, SUM(balance) AS aged
            FROM v_ageing_monthly GROUP BY ALL
        ) AS g
        JOIN v_ar_kpi_monthly AS k USING (month_end, dimension, member)
        WHERE ABS(g.aged - k.closing_ar) > 0.01""",
}


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check."""

    name: str
    passed: bool
    detail: str


def independent_balance_check(con: duckdb.DuckDBPyConnection) -> CheckResult:
    """Recompute AR at the as-of date in pandas from the raw facts and compare with the mart."""
    as_of = con.execute("SELECT as_of_date FROM etl_batch").fetchall()[0][0]
    invoices = con.execute("SELECT invoice_key, amount, written_off_amount FROM fact_invoice").df()
    payments = con.execute("SELECT invoice_key, amount FROM fact_payment").df()
    paid = payments.groupby("invoice_key")["amount"].sum()
    balance = (
        invoices.set_index("invoice_key")["amount"].astype(float)
        - paid.reindex(invoices["invoice_key"]).fillna(0).to_numpy(dtype=float)
        - invoices.set_index("invoice_key")["written_off_amount"].astype(float)
    )
    expected = float(balance[balance > 0.004].sum())
    actual = con.execute(
        "SELECT CAST(SUM(balance) AS DOUBLE) FROM fact_ar_snapshot WHERE snapshot_date = ?", [as_of]
    ).fetchall()[0][0]
    diff = abs(expected - actual)
    return CheckResult(
        "Latest AR matches an independent pandas recalculation",
        diff < 0.01,
        f"pandas £{expected:,.2f} vs SQL £{actual:,.2f}",
    )


def run_checks(con: duckdb.DuckDBPyConnection) -> list[CheckResult]:
    """Run every check and return the results in a stable order."""
    results = []
    for name, sql in SQL_CHECKS.items():
        bad = con.execute(sql).fetchall()[0][0]
        results.append(CheckResult(name, bad == 0, "ok" if bad == 0 else f"{bad} failing rows"))
    results.append(independent_balance_check(con))
    return results

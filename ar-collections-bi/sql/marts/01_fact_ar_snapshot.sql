-- fact_ar_snapshot: periodic snapshot of every open invoice at every month end.
-- Grain: one invoice x one month end where the invoice still has a balance.
-- Balances are rebuilt from the transactions, so history is reproducible ("as it was"),
-- not just "as it is now".
CREATE OR REPLACE TABLE fact_ar_snapshot AS
WITH month_ends AS (
    SELECT d.date_key AS snapshot_date
    FROM dim_date AS d
    WHERE d.is_month_end
      AND d.date_key >= (SELECT MIN(invoice_date) FROM fact_invoice)
      AND d.date_key <= (SELECT as_of_date FROM etl_batch)
),

paid_to_date AS (
    SELECT
        m.snapshot_date,
        p.invoice_key,
        SUM(p.amount) AS paid_amount
    FROM month_ends AS m
    INNER JOIN fact_payment AS p ON p.payment_date <= m.snapshot_date
    GROUP BY m.snapshot_date, p.invoice_key
),

balances AS (
    SELECT
        m.snapshot_date,
        i.invoice_key,
        i.customer_key,
        i.is_disputed,
        date_diff('day', i.due_date, m.snapshot_date) AS days_past_due,
        i.amount
        - COALESCE(p.paid_amount, 0)
        - CASE WHEN i.written_off_date <= m.snapshot_date THEN i.written_off_amount ELSE 0 END AS balance
    FROM month_ends AS m
    INNER JOIN fact_invoice AS i ON i.invoice_date <= m.snapshot_date
    LEFT JOIN paid_to_date AS p
        ON p.snapshot_date = m.snapshot_date AND p.invoice_key = i.invoice_key
)

SELECT
    b.snapshot_date,
    b.invoice_key,
    b.customer_key,
    ab.bucket_key,
    b.days_past_due,
    b.is_disputed,
    CAST(b.balance AS DECIMAL(14, 2)) AS balance
FROM balances AS b
-- Banding dimension joined on a range: each balance lands in exactly one bucket.
INNER JOIN dim_ageing_bucket AS ab
    ON b.days_past_due BETWEEN ab.min_days_past_due AND ab.max_days_past_due
WHERE b.balance > 0;

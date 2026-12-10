-- fact_ar_customer_month: customer x month periodic snapshot with additive flows and balances.
-- Every KPI view rolls up from here, so all slices share one set of numbers.
-- Grain: one customer x one month end (every customer appears in every month).
CREATE OR REPLACE TABLE fact_ar_customer_month AS
WITH month_ends AS (
    SELECT d.date_key AS month_end, d.month_start
    FROM dim_date AS d
    WHERE d.is_month_end
      AND d.date_key >= (SELECT MIN(invoice_date) FROM fact_invoice)
      AND d.date_key <= (SELECT as_of_date FROM etl_batch)
),

grid AS (
    SELECT m.month_end, m.month_start, c.customer_key
    FROM month_ends AS m
    CROSS JOIN dim_customer AS c
),

balances AS (
    SELECT
        s.snapshot_date AS month_end,
        s.customer_key,
        SUM(s.balance) AS closing_ar,
        SUM(s.balance) FILTER (WHERE s.days_past_due <= 0) AS current_ar,
        SUM(s.balance) FILTER (WHERE s.days_past_due > 0) AS overdue_ar,
        SUM(s.balance) FILTER (WHERE s.days_past_due > 90) AS ar_over_90,
        SUM(s.balance) FILTER (WHERE s.is_disputed) AS disputed_ar
    FROM fact_ar_snapshot AS s
    GROUP BY s.snapshot_date, s.customer_key
),

invoiced AS (
    SELECT last_day(invoice_date) AS month_end, customer_key, SUM(amount) AS invoiced
    FROM fact_invoice
    GROUP BY ALL
),

collected AS (
    SELECT last_day(payment_date) AS month_end, customer_key, SUM(amount) AS collected
    FROM fact_payment
    GROUP BY ALL
),

written_off AS (
    SELECT last_day(written_off_date) AS month_end, customer_key, SUM(written_off_amount) AS written_off
    FROM fact_invoice
    WHERE written_off_date IS NOT NULL
    GROUP BY ALL
)

SELECT
    g.month_end,
    g.month_start,
    g.customer_key,
    COALESCE(i.invoiced, 0) AS invoiced,
    COALESCE(c.collected, 0) AS collected,
    COALESCE(w.written_off, 0) AS written_off,
    COALESCE(b.closing_ar, 0) AS closing_ar,
    COALESCE(b.current_ar, 0) AS current_ar,
    COALESCE(b.overdue_ar, 0) AS overdue_ar,
    COALESCE(b.ar_over_90, 0) AS ar_over_90,
    COALESCE(b.disputed_ar, 0) AS disputed_ar
FROM grid AS g
LEFT JOIN balances AS b USING (month_end, customer_key)
LEFT JOIN invoiced AS i USING (month_end, customer_key)
LEFT JOIN collected AS c USING (month_end, customer_key)
LEFT JOIN written_off AS w USING (month_end, customer_key);

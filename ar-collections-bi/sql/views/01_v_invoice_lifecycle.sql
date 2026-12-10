-- v_invoice_lifecycle: one row per invoice with its settlement date and payment behaviour.
-- An invoice is settled on the first payment date where the running total of cash reaches
-- the invoice amount (running SUM window + QUALIFY). Partly paid invoices are not settled.
CREATE OR REPLACE VIEW v_invoice_lifecycle AS
WITH running AS (
    SELECT
        p.invoice_key,
        p.payment_date,
        SUM(p.amount) OVER (
            PARTITION BY p.invoice_key ORDER BY p.payment_date, p.payment_key
        ) AS cumulative_paid
    FROM fact_payment AS p
),

settled AS (
    SELECT r.invoice_key, r.payment_date AS settled_date
    FROM running AS r
    INNER JOIN fact_invoice AS i USING (invoice_key)
    WHERE r.cumulative_paid >= i.amount
    QUALIFY ROW_NUMBER() OVER (PARTITION BY r.invoice_key ORDER BY r.payment_date) = 1
),

paid AS (
    SELECT invoice_key, SUM(amount) AS paid_amount, COUNT(*) AS payment_count
    FROM fact_payment
    GROUP BY invoice_key
)

SELECT
    i.invoice_key,
    i.invoice_no,
    i.customer_key,
    c.segment,
    c.region,
    c.collector_key,
    c.risk_band,
    i.invoice_date,
    i.due_date,
    i.amount,
    i.is_disputed,
    i.dispute_reason,
    COALESCE(p.paid_amount, 0) AS paid_amount,
    COALESCE(p.payment_count, 0) AS payment_count,
    i.written_off_amount,
    s.settled_date,
    date_diff('day', i.invoice_date, s.settled_date) AS days_to_pay,
    date_diff('day', i.due_date, s.settled_date) AS days_late,
    s.settled_date <= i.due_date AS paid_on_time,
    CASE
        WHEN s.settled_date IS NOT NULL THEN 'Paid'
        WHEN i.written_off_amount > 0 THEN 'Written off'
        WHEN i.due_date < (SELECT as_of_date FROM etl_batch) THEN 'Overdue'
        ELSE 'Open'
    END AS status
FROM fact_invoice AS i
INNER JOIN dim_customer AS c USING (customer_key)
LEFT JOIN paid AS p USING (invoice_key)
LEFT JOIN settled AS s USING (invoice_key);

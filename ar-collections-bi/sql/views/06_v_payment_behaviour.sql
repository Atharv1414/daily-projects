-- v_payment_behaviour: how each segment pays, by the quarter in which invoices were settled.
-- Days are value-weighted so a few small invoices cannot hide a slow-paying large account.
CREATE OR REPLACE VIEW v_payment_behaviour AS
SELECT
    segment,
    date_trunc('quarter', settled_date)::DATE AS settled_quarter,
    COUNT(*) AS invoices_settled,
    CAST(SUM(amount) AS DOUBLE) AS value_settled,
    ROUND(SUM(amount * days_to_pay) / SUM(amount), 1) AS weighted_days_to_pay,
    ROUND(SUM(amount * days_late) / SUM(amount), 1) AS weighted_days_late,
    ROUND(AVG(CASE WHEN paid_on_time THEN 100.0 ELSE 0 END), 1) AS paid_on_time_pct
FROM v_invoice_lifecycle
WHERE settled_date >= (SELECT report_start FROM etl_batch)
GROUP BY segment, settled_quarter;

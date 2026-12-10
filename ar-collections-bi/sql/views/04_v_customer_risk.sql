-- v_customer_risk: the credit controller's worklist at the latest month end.
-- One row per customer with a balance: exposure, credit-limit use, recent payment behaviour,
-- overdue rank (overall and within region), Pareto share and a rule-based next action.
CREATE OR REPLACE VIEW v_customer_risk AS
WITH latest AS (
    SELECT *
    FROM fact_ar_customer_month
    WHERE month_end = (SELECT as_of_date FROM etl_batch)
      AND closing_ar > 0
),

recent_payments AS (
    -- Value-weighted lateness of invoices settled in the last six months.
    SELECT
        customer_key,
        SUM(amount * days_late) / SUM(amount) AS weighted_days_late,
        AVG(days_to_pay) AS avg_days_to_pay,
        COUNT(*) AS invoices_settled_6m
    FROM v_invoice_lifecycle
    WHERE settled_date > (SELECT as_of_date FROM etl_batch) - INTERVAL 6 MONTH
    GROUP BY customer_key
),

scored AS (
    SELECT
        c.account_code,
        c.customer_name,
        c.segment,
        c.region,
        col.collector_name,
        c.risk_band,
        c.payment_terms_days,
        CAST(c.credit_limit AS DOUBLE) AS credit_limit,
        CAST(l.closing_ar AS DOUBLE) AS balance,
        CAST(l.overdue_ar AS DOUBLE) AS overdue,
        CAST(l.ar_over_90 AS DOUBLE) AS over_90,
        CAST(l.disputed_ar AS DOUBLE) AS disputed,
        ROUND(l.closing_ar / c.credit_limit * 100, 1) AS credit_utilisation_pct,
        l.closing_ar > c.credit_limit AS over_credit_limit,
        ROUND(r.weighted_days_late, 1) AS weighted_days_late_6m,
        ROUND(r.avg_days_to_pay, 1) AS avg_days_to_pay_6m,
        COALESCE(r.invoices_settled_6m, 0) AS invoices_settled_6m
    FROM latest AS l
    INNER JOIN dim_customer AS c USING (customer_key)
    INNER JOIN dim_collector AS col USING (collector_key)
    LEFT JOIN recent_payments AS r USING (customer_key)
)

SELECT
    *,
    RANK() OVER (ORDER BY overdue DESC) AS overdue_rank,
    RANK() OVER (PARTITION BY region ORDER BY overdue DESC) AS region_overdue_rank,
    ROUND(
        SUM(overdue) OVER (ORDER BY overdue DESC, account_code ROWS UNBOUNDED PRECEDING)
        / NULLIF(SUM(overdue) OVER (), 0) * 100, 1
    ) AS cumulative_overdue_share_pct,
    CASE
        WHEN over_90 > 0 AND risk_band = 'D' THEN 'Stop account, refer to collections'
        WHEN over_credit_limit AND overdue > 0 THEN 'Credit hold until overdue cleared'
        WHEN disputed > 0 AND disputed >= overdue * 0.5 THEN 'Resolve dispute with sales'
        WHEN overdue > 0 AND weighted_days_late_6m > 15 THEN 'Escalate: call and statement'
        WHEN overdue > 0 THEN 'Reminder email'
        ELSE 'No action'
    END AS next_action
FROM scored;

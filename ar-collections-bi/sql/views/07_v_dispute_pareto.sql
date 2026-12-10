-- v_dispute_pareto: why invoices are disputed and what each reason costs in cash delay.
-- Invoices raised in the reporting window; running-total window gives the Pareto curve.
CREATE OR REPLACE VIEW v_dispute_pareto AS
WITH window_invoices AS (
    SELECT *
    FROM v_invoice_lifecycle
    WHERE invoice_date >= (SELECT report_start FROM etl_batch)
),

clean AS (
    SELECT SUM(amount * days_late) / SUM(amount) AS clean_days_late
    FROM window_invoices
    WHERE NOT is_disputed AND settled_date IS NOT NULL
),

by_reason AS (
    SELECT
        dispute_reason,
        COUNT(*) AS invoices,
        SUM(amount) AS value,
        SUM(amount * days_late) FILTER (WHERE settled_date IS NOT NULL)
            / SUM(amount) FILTER (WHERE settled_date IS NOT NULL) AS weighted_days_late
    FROM window_invoices
    WHERE is_disputed
    GROUP BY dispute_reason
)

SELECT
    b.dispute_reason,
    b.invoices,
    CAST(b.value AS DOUBLE) AS value,
    ROUND(b.weighted_days_late, 1) AS weighted_days_late,
    ROUND(b.weighted_days_late - c.clean_days_late, 1) AS extra_days_vs_clean,
    ROUND(b.value / SUM(b.value) OVER () * 100, 1) AS value_share_pct,
    ROUND(
        SUM(b.value) OVER (ORDER BY b.value DESC ROWS UNBOUNDED PRECEDING) / SUM(b.value) OVER () * 100, 1
    ) AS cumulative_share_pct
FROM by_reason AS b
CROSS JOIN clean AS c;

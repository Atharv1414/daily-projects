-- v_ar_kpi_monthly: the governed monthly KPI set, sliced by any dimension.
-- GROUPING SETS rolls the customer-month fact up to the whole business and to each region,
-- segment and collector in one pass; `dimension` / `member` identify the slice.
-- Ratios are computed only after the roll-up, so every slice is volume-weighted.
--   DSO (3-month)       = closing AR / invoiced in last 3 months x days in those months
--   Best possible DSO   = current (not yet due) AR on the same basis
--   Avg days delinquent = DSO - best possible DSO
--   CEI %               = (opening AR + invoiced - closing AR) / (opening AR + invoiced - current AR)
CREATE OR REPLACE VIEW v_ar_kpi_monthly AS
WITH base AS (
    SELECT f.*, c.region, c.segment, col.collector_name
    FROM fact_ar_customer_month AS f
    INNER JOIN dim_customer AS c USING (customer_key)
    INNER JOIN dim_collector AS col USING (collector_key)
),

rolled AS (
    SELECT
        month_end,
        month_start,
        CASE
            WHEN GROUPING(region) = 0 THEN 'Region'
            WHEN GROUPING(segment) = 0 THEN 'Segment'
            WHEN GROUPING(collector_name) = 0 THEN 'Collector'
            ELSE 'All'
        END AS dimension,
        COALESCE(region, segment, collector_name, 'All') AS member,
        COUNT(DISTINCT customer_key) FILTER (WHERE closing_ar > 0) AS accounts_with_balance,
        SUM(invoiced) AS invoiced,
        SUM(collected) AS collected,
        SUM(written_off) AS written_off,
        SUM(closing_ar) AS closing_ar,
        SUM(current_ar) AS current_ar,
        SUM(overdue_ar) AS overdue_ar,
        SUM(ar_over_90) AS ar_over_90,
        SUM(disputed_ar) AS disputed_ar
    FROM base
    GROUP BY GROUPING SETS (
        (month_end, month_start),
        (month_end, month_start, region),
        (month_end, month_start, segment),
        (month_end, month_start, collector_name)
    )
),

windowed AS (
    SELECT
        *,
        COALESCE(LAG(closing_ar) OVER w, 0) AS opening_ar,
        SUM(invoiced) OVER (w ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS invoiced_3m,
        date_diff('day', LAG(month_start, 2) OVER w, month_end) + 1 AS days_3m
    FROM rolled
    WINDOW w AS (PARTITION BY dimension, member ORDER BY month_end)
)

SELECT
    month_end,
    strftime(month_end, '%b %Y') AS month_label,
    dimension,
    member,
    accounts_with_balance,
    CAST(opening_ar AS DOUBLE) AS opening_ar,
    CAST(invoiced AS DOUBLE) AS invoiced,
    CAST(collected AS DOUBLE) AS collected,
    CAST(written_off AS DOUBLE) AS written_off,
    CAST(closing_ar AS DOUBLE) AS closing_ar,
    CAST(current_ar AS DOUBLE) AS current_ar,
    CAST(overdue_ar AS DOUBLE) AS overdue_ar,
    CAST(ar_over_90 AS DOUBLE) AS ar_over_90,
    CAST(disputed_ar AS DOUBLE) AS disputed_ar,
    CAST(invoiced_3m AS DOUBLE) AS invoiced_3m,
    ROUND(closing_ar / NULLIF(invoiced_3m, 0) * days_3m, 1) AS dso_days,
    ROUND(current_ar / NULLIF(invoiced_3m, 0) * days_3m, 1) AS best_possible_dso_days,
    ROUND((closing_ar - current_ar) / NULLIF(invoiced_3m, 0) * days_3m, 1) AS avg_days_delinquent,
    ROUND(
        (opening_ar + invoiced - closing_ar) / NULLIF(opening_ar + invoiced - current_ar, 0) * 100, 1
    ) AS cei_pct,
    ROUND(overdue_ar / NULLIF(closing_ar, 0) * 100, 1) AS overdue_pct,
    ROUND(ar_over_90 / NULLIF(closing_ar, 0) * 100, 1) AS over_90_pct,
    ROUND(disputed_ar / NULLIF(closing_ar, 0) * 100, 1) AS disputed_pct
FROM windowed
WHERE month_end >= (SELECT report_start FROM etl_batch);

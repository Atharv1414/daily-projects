-- v_ageing_monthly: aged debt by bucket at each month end, for every slice.
-- Same dimension / member convention as v_ar_kpi_monthly so the dashboard can filter both.
CREATE OR REPLACE VIEW v_ageing_monthly AS
WITH base AS (
    SELECT s.snapshot_date AS month_end, s.bucket_key, s.balance, c.region, c.segment, col.collector_name
    FROM fact_ar_snapshot AS s
    INNER JOIN dim_customer AS c USING (customer_key)
    INNER JOIN dim_collector AS col USING (collector_key)
    WHERE s.snapshot_date >= (SELECT report_start FROM etl_batch)
),

rolled AS (
    SELECT
        month_end,
        bucket_key,
        CASE
            WHEN GROUPING(region) = 0 THEN 'Region'
            WHEN GROUPING(segment) = 0 THEN 'Segment'
            WHEN GROUPING(collector_name) = 0 THEN 'Collector'
            ELSE 'All'
        END AS dimension,
        COALESCE(region, segment, collector_name, 'All') AS member,
        SUM(balance) AS balance
    FROM base
    GROUP BY GROUPING SETS (
        (month_end, bucket_key),
        (month_end, bucket_key, region),
        (month_end, bucket_key, segment),
        (month_end, bucket_key, collector_name)
    )
)

SELECT
    r.month_end,
    r.dimension,
    r.member,
    r.bucket_key,
    b.bucket_label,
    CAST(r.balance AS DOUBLE) AS balance,
    ROUND(r.balance / SUM(r.balance) OVER (PARTITION BY r.month_end, r.dimension, r.member) * 100, 1)
        AS share_pct
FROM rolled AS r
INNER JOIN dim_ageing_bucket AS b USING (bucket_key);

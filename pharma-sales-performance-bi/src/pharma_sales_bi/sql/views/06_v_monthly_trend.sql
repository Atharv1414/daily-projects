-- National and regional monthly trend with year-on-year growth (LAG over 12 months)
-- and a rolling 3-month market share.
CREATE OR REPLACE VIEW v_monthly_trend AS
WITH m AS (
    SELECT region_name, month_key, ANY_VALUE(month_label) AS month_label,
           SUM(units) AS units, SUM(net_sales) AS net_sales, SUM(class_units) AS class_units,
           SUM(new_starts) AS new_starts, SUM(stops) AS stops
    FROM v_account_month
    GROUP BY GROUPING SETS ((region_name, month_key), (month_key))
)
SELECT
    COALESCE(m.region_name, 'UK total') AS region_name,
    m.month_key,
    m.month_label,
    m.units,
    ROUND(m.net_sales, 2) AS net_sales,
    m.class_units,
    ROUND(m.units / m.class_units, 4) AS market_share,
    ROUND(SUM(m.units) OVER w3 / SUM(m.class_units) OVER w3, 4) AS market_share_3m,
    ROUND(m.net_sales / LAG(m.net_sales, 12) OVER w - 1, 4) AS net_sales_yoy,
    m.new_starts,
    m.stops,
    t.target_net_sales
FROM m
LEFT JOIN (
    SELECT t.month_key, COALESCE(r.region_name, 'UK total') AS region_name,
           SUM(t.target_net_sales) AS target_net_sales
    FROM fact_region_target AS t JOIN dim_region AS r USING (region_key)
    GROUP BY GROUPING SETS ((t.month_key, r.region_name), (t.month_key))
) AS t ON t.month_key = m.month_key AND t.region_name = COALESCE(m.region_name, 'UK total')
WINDOW
    w AS (PARTITION BY m.region_name ORDER BY m.month_key),
    w3 AS (PARTITION BY m.region_name ORDER BY m.month_key ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
ORDER BY region_name, m.month_key;

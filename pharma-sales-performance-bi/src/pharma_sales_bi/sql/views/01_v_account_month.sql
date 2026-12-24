-- One row per account x month with every additive measure side by side.
-- All KPI views below aggregate from here, so every number shares one definition.
CREATE OR REPLACE VIEW v_account_month AS
WITH class_units AS (
    SELECT month_key, account_key, SUM(units) AS class_units
    FROM fact_market_units
    GROUP BY ALL
)
SELECT
    m.month_key,
    m.year,
    m.month,
    m.month_label,
    a.account_key,
    a.account_code,
    a.account_name,
    a.segment,
    r.region_name,
    s.units,
    s.net_sales,
    c.class_units,
    p.new_starts,
    p.stops,
    p.active_patients,
    p.eligible_patients,
    f.calls
FROM fact_sales AS s
JOIN dim_month AS m USING (month_key)
JOIN dim_account AS a USING (account_key)
JOIN dim_region AS r USING (region_key)
JOIN class_units AS c USING (month_key, account_key)
JOIN fact_patients AS p USING (month_key, account_key)
JOIN fact_field_calls AS f USING (month_key, account_key);

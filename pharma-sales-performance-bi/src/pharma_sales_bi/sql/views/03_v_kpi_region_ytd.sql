-- Year-to-date KPI scorecard by region. Definitions: docs/KPI_DEFINITIONS.md.
CREATE OR REPLACE VIEW v_kpi_region_ytd AS
WITH p AS (SELECT * FROM v_reporting_period),
base AS (
    SELECT
        am.region_name,
        SUM(am.net_sales) FILTER (WHERE am.year = p.cy) AS net_sales_ytd,
        SUM(am.net_sales) FILTER (WHERE am.year = p.py) AS net_sales_pytd,
        SUM(am.units) FILTER (WHERE am.year = p.cy) AS units_ytd,
        SUM(am.units) FILTER (WHERE am.year = p.py) AS units_pytd,
        SUM(am.class_units) FILTER (WHERE am.year = p.cy) AS class_units_ytd,
        SUM(am.new_starts) FILTER (WHERE am.year = p.cy) AS new_starts_ytd,
        SUM(am.stops) FILTER (WHERE am.year = p.cy) AS stops_ytd,
        SUM(am.calls) FILTER (WHERE am.year = p.cy) AS calls_ytd,
        SUM(am.active_patients) FILTER (WHERE am.month_key = p.latest_month_key) AS active_patients,
        SUM(am.eligible_patients) FILTER (WHERE am.month_key = p.latest_month_key) AS eligible_patients
    FROM v_account_month AS am, p
    WHERE am.month <= p.last_month
    GROUP BY am.region_name
),
tgt AS (
    SELECT r.region_name, SUM(t.target_units) AS target_units_ytd, SUM(t.target_net_sales) AS target_ytd
    FROM fact_region_target AS t
    JOIN dim_region AS r USING (region_key), p
    WHERE t.month_key // 100 = p.cy AND t.month_key % 100 <= p.last_month
    GROUP BY r.region_name
)
SELECT
    b.region_name,
    ROUND(b.net_sales_ytd, 2) AS net_sales_ytd,
    ROUND(b.net_sales_pytd, 2) AS net_sales_pytd,
    ROUND(b.net_sales_ytd / b.net_sales_pytd - 1, 4) AS net_sales_growth,
    b.units_ytd,
    b.class_units_ytd,
    ROUND(t.target_ytd, 2) AS target_net_sales_ytd,
    ROUND(b.net_sales_ytd / t.target_ytd, 4) AS target_attainment,
    ROUND(b.units_ytd / b.class_units_ytd, 4) AS market_share,
    ROUND(b.active_patients / b.eligible_patients, 4) AS penetration,
    b.new_starts_ytd,
    b.stops_ytd,
    b.new_starts_ytd - b.stops_ytd AS net_patient_adds,
    b.active_patients,
    b.eligible_patients,
    b.calls_ytd,
    ROUND(b.calls_ytd / b.eligible_patients, 3) AS calls_per_eligible_patient,
    ROUND(b.new_starts_ytd / NULLIF(b.calls_ytd, 0) * 10, 2) AS starts_per_10_calls,
    RANK() OVER (ORDER BY b.net_sales_ytd / t.target_ytd DESC) AS attainment_rank
FROM base AS b
JOIN tgt AS t USING (region_name)
ORDER BY attainment_rank;

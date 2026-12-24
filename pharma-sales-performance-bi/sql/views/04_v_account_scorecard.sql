-- Account drill-down: the same YTD KPIs at hospital level, plus share change since Q1 and the
-- untreated opportunity (eligible patients not on our brand) ranked within each region.
CREATE OR REPLACE VIEW v_account_scorecard AS
WITH p AS (SELECT * FROM v_reporting_period),
ytd AS (
    SELECT
        am.account_code, am.account_name, am.region_name, am.segment,
        SUM(am.net_sales) FILTER (WHERE am.year = p.cy) AS net_sales_ytd,
        SUM(am.net_sales) FILTER (WHERE am.year = p.py) AS net_sales_pytd,
        SUM(am.units) FILTER (WHERE am.year = p.cy) AS units_ytd,
        SUM(am.class_units) FILTER (WHERE am.year = p.cy) AS class_units_ytd,
        SUM(am.units) FILTER (WHERE am.year = p.cy AND am.month <= 3)
            / SUM(am.class_units) FILTER (WHERE am.year = p.cy AND am.month <= 3) AS share_q1,
        SUM(am.units) FILTER (WHERE am.month_key > p.latest_month_key - 3 AND am.year = p.cy)
            / SUM(am.class_units) FILTER (WHERE am.month_key > p.latest_month_key - 3 AND am.year = p.cy)
            AS share_last_3m,
        SUM(am.new_starts) FILTER (WHERE am.year = p.cy) AS new_starts_ytd,
        SUM(am.stops) FILTER (WHERE am.year = p.cy) AS stops_ytd,
        SUM(am.calls) FILTER (WHERE am.year = p.cy) AS calls_ytd,
        SUM(am.active_patients) FILTER (WHERE am.month_key = p.latest_month_key) AS active_patients,
        SUM(am.eligible_patients) FILTER (WHERE am.month_key = p.latest_month_key) AS eligible_patients
    FROM v_account_month AS am, p
    WHERE am.month <= p.last_month
    GROUP BY ALL
)
SELECT
    account_code, account_name, region_name, segment,
    ROUND(net_sales_ytd, 2) AS net_sales_ytd,
    ROUND(net_sales_ytd / net_sales_pytd - 1, 4) AS net_sales_growth,
    units_ytd,
    class_units_ytd,
    ROUND(units_ytd / class_units_ytd, 4) AS market_share,
    ROUND(share_last_3m - share_q1, 4) AS share_change_pts,
    ROUND(active_patients / eligible_patients, 4) AS penetration,
    new_starts_ytd,
    stops_ytd,
    new_starts_ytd - stops_ytd AS net_patient_adds,
    ROUND(stops_ytd / NULLIF(new_starts_ytd, 0), 3) AS stop_to_start_ratio,
    active_patients,
    eligible_patients,
    eligible_patients - active_patients AS untreated_opportunity,
    calls_ytd,
    ROUND(calls_ytd / eligible_patients, 3) AS calls_per_eligible_patient,
    ROW_NUMBER() OVER (PARTITION BY region_name ORDER BY eligible_patients - active_patients DESC)
        AS opportunity_rank_in_region
FROM ytd
ORDER BY region_name, opportunity_rank_in_region;

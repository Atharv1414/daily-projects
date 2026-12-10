-- v_collector_scorecard: one row per credit controller at the latest month end.
-- Reads the governed KPI view, so the numbers match the dashboard exactly.
-- 3-month rolling averages smooth out month-end timing; RANK orders the team by CEI.
CREATE OR REPLACE VIEW v_collector_scorecard AS
WITH k AS (
    SELECT
        *,
        AVG(cei_pct) OVER w3 AS cei_3m_avg,
        SUM(collected) OVER w3 AS collected_3m,
        LAG(dso_days) OVER (PARTITION BY member ORDER BY month_end) AS dso_prev_month
    FROM v_ar_kpi_monthly
    WHERE dimension = 'Collector'
    WINDOW w3 AS (PARTITION BY member ORDER BY month_end ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)
),

portfolio AS (
    SELECT collector_key, COUNT(*) AS accounts
    FROM dim_customer
    GROUP BY collector_key
)

SELECT
    col.collector_name,
    col.team_region,
    p.accounts,
    k.closing_ar,
    k.overdue_pct,
    k.over_90_pct,
    k.dso_days,
    ROUND(k.dso_days - k.dso_prev_month, 1) AS dso_change,
    ROUND(k.cei_3m_avg, 1) AS cei_3m_avg,
    k.collected_3m,
    RANK() OVER (ORDER BY k.cei_3m_avg DESC) AS cei_rank
FROM k
INNER JOIN dim_collector AS col ON col.collector_name = k.member
INNER JOIN portfolio AS p USING (collector_key)
WHERE k.month_end = (SELECT as_of_date FROM etl_batch);

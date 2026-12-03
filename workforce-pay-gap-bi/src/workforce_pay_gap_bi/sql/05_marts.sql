-- ---------------------------------------------------------------------------------------
-- Gender pay gap (UK statutory method, private-sector snapshot date 5 April).
-- Relevant employees: employed on the snapshot date. Full-pay relevant employees: also
-- paid in full in the pay period containing the snapshot (not on reduced pay for leave).
-- Employees without a recorded binary gender cannot be placed and are counted separately.
-- ---------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart_gpg_employee AS
WITH years AS (
    SELECT
        y AS report_year,
        make_date(y, 4, 5) AS snapshot_date,
        make_date(y, 4, 1) AS pay_period
    FROM range(2022, 2027) AS t (y)
),
relevant AS (
    SELECT
        y.report_year,
        y.snapshot_date,
        y.pay_period,
        e.employee_id,
        e.gender,
        e.division
    FROM years AS y
    INNER JOIN dim_employee AS e
        ON y.snapshot_date BETWEEN e.valid_from AND e.valid_to
        AND e.status IN ('active', 'on leave')
),
bonus AS (
    SELECT
        y.report_year,
        p.employee_id,
        sum(p.bonus_pay) AS bonus_12m
    FROM years AS y
    INNER JOIN fact_pay AS p
        ON p.pay_period >= y.pay_period - INTERVAL 12 MONTH
        AND p.pay_period < y.pay_period
    GROUP BY ALL
)
SELECT
    r.report_year,
    r.snapshot_date,
    r.employee_id,
    r.gender,
    r.division,
    p.hourly_rate,
    p.employee_id IS NOT NULL AND NOT p.reduced_pay_leave AS full_pay_relevant,
    coalesce(b.bonus_12m, 0) AS bonus_12m
FROM relevant AS r
LEFT JOIN fact_pay AS p
    ON r.employee_id = p.employee_id AND r.pay_period = p.pay_period
LEFT JOIN bonus AS b
    ON r.report_year = b.report_year AND r.employee_id = b.employee_id;

-- Pay quartiles: full-pay relevant employees ranked by hourly rate (to the penny) and cut
-- into four equal groups. Within a tie, men and women alternate so that a run of equal
-- rates straddling a boundary is split evenly, as the government guidance asks.
CREATE OR REPLACE TABLE mart_gpg_quartile_members AS
WITH eligible AS (
    SELECT
        *,
        CAST(floor(hourly_rate * 100 + 0.5) AS BIGINT) AS rate_pence,
        row_number() OVER (
            PARTITION BY report_year, CAST(floor(hourly_rate * 100 + 0.5) AS BIGINT), gender
            ORDER BY employee_id
        ) AS tie_rank
    FROM mart_gpg_employee
    WHERE full_pay_relevant AND gender IN ('F', 'M')
)
SELECT
    report_year,
    employee_id,
    gender,
    hourly_rate,
    ntile(4) OVER (
        PARTITION BY report_year ORDER BY rate_pence, tie_rank, gender
    ) AS quartile
FROM eligible;

CREATE OR REPLACE TABLE mart_gpg_quartiles AS
SELECT
    report_year,
    quartile,
    CASE quartile
        WHEN 1 THEN 'Lower'
        WHEN 2 THEN 'Lower middle'
        WHEN 3 THEN 'Upper middle'
        ELSE 'Upper'
    END AS quartile_name,
    count(*) AS employees,
    round(100.0 * count(*) FILTER (WHERE gender = 'F') / count(*), 1) AS pct_female,
    round(100.0 * count(*) FILTER (WHERE gender = 'M') / count(*), 1) AS pct_male,
    min(hourly_rate) AS min_hourly_rate,
    max(hourly_rate) AS max_hourly_rate
FROM mart_gpg_quartile_members
GROUP BY ALL
ORDER BY report_year, quartile;

CREATE OR REPLACE TABLE mart_gpg_summary AS
WITH pay AS (
    SELECT
        report_year,
        avg(hourly_rate) FILTER (WHERE gender = 'M') AS mean_m,
        avg(hourly_rate) FILTER (WHERE gender = 'F') AS mean_f,
        median(hourly_rate) FILTER (WHERE gender = 'M') AS median_m,
        median(hourly_rate) FILTER (WHERE gender = 'F') AS median_f,
        count(*) AS full_pay_relevant
    FROM mart_gpg_employee
    WHERE full_pay_relevant AND gender IN ('F', 'M')
    GROUP BY report_year
),
bonus AS (
    SELECT
        report_year,
        avg(bonus_12m) FILTER (WHERE gender = 'M' AND bonus_12m > 0) AS bonus_mean_m,
        avg(bonus_12m) FILTER (WHERE gender = 'F' AND bonus_12m > 0) AS bonus_mean_f,
        median(bonus_12m) FILTER (WHERE gender = 'M' AND bonus_12m > 0) AS bonus_median_m,
        median(bonus_12m) FILTER (WHERE gender = 'F' AND bonus_12m > 0) AS bonus_median_f,
        100.0 * count(*) FILTER (WHERE gender = 'M' AND bonus_12m > 0)
        / nullif(count(*) FILTER (WHERE gender = 'M'), 0) AS pct_m_bonus,
        100.0 * count(*) FILTER (WHERE gender = 'F' AND bonus_12m > 0)
        / nullif(count(*) FILTER (WHERE gender = 'F'), 0) AS pct_f_bonus,
        count(*) FILTER (WHERE gender IN ('F', 'M')) AS relevant_employees,
        count(*) FILTER (WHERE gender = 'Unknown') AS unknown_gender
    FROM mart_gpg_employee
    GROUP BY report_year
)
SELECT
    p.report_year,
    make_date(p.report_year, 4, 5) AS snapshot_date,
    b.relevant_employees,
    p.full_pay_relevant,
    b.unknown_gender,
    round(100 * (p.mean_m - p.mean_f) / p.mean_m, 1) AS mean_gap_pct,
    round(100 * (p.median_m - p.median_f) / p.median_m, 1) AS median_gap_pct,
    round(100 * (b.bonus_mean_m - b.bonus_mean_f) / b.bonus_mean_m, 1) AS bonus_mean_gap_pct,
    round(100 * (b.bonus_median_m - b.bonus_median_f) / b.bonus_median_m, 1)
        AS bonus_median_gap_pct,
    round(b.pct_m_bonus, 1) AS pct_male_bonus,
    round(b.pct_f_bonus, 1) AS pct_female_bonus,
    round(p.mean_m, 2) AS mean_hourly_male,
    round(p.mean_f, 2) AS mean_hourly_female
FROM pay AS p
INNER JOIN bonus AS b ON p.report_year = b.report_year
ORDER BY p.report_year;

-- ---------------------------------------------------------------------------------------
-- Attrition: monthly leavers and rolling twelve-month turnover, per division and for the
-- whole group (GROUPING SETS), using the month-end headcount snapshot as the denominator.
-- ---------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE mart_attrition_monthly AS
WITH heads AS (
    SELECT
        month_start,
        coalesce(division, 'Group') AS division,
        count(*) AS headcount
    FROM fact_headcount_monthly
    GROUP BY GROUPING SETS ((month_start, division), (month_start))
),
leavers AS (
    SELECT
        month_start,
        coalesce(division, 'Group') AS division,
        count(*) AS leavers,
        count(*) FILTER (WHERE voluntary) AS voluntary_leavers,
        count(*) FILTER (WHERE tenure_months < 12) AS leavers_under_1y
    FROM fact_movements
    WHERE movement = 'TERMINATION'
    GROUP BY GROUPING SETS ((month_start, division), (month_start))
),
joined AS (
    SELECT
        h.month_start,
        h.division,
        h.headcount,
        coalesce(l.leavers, 0) AS leavers,
        coalesce(l.voluntary_leavers, 0) AS voluntary_leavers,
        coalesce(l.leavers_under_1y, 0) AS leavers_under_1y
    FROM heads AS h
    LEFT JOIN leavers AS l
        ON h.month_start = l.month_start AND h.division = l.division
)
SELECT
    *,
    count(*) OVER w12 AS months_in_window,
    round(100.0 * sum(leavers) OVER w12 / avg(headcount) OVER w12, 1) AS turnover_12m_pct,
    round(100.0 * sum(voluntary_leavers) OVER w12 / avg(headcount) OVER w12, 1)
        AS voluntary_turnover_12m_pct
FROM joined
WINDOW w12 AS (PARTITION BY division ORDER BY month_start ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
ORDER BY division, month_start;

-- Headcount and FTE at the latest month end, with subtotals for every division and
-- grade band and a grand total (ROLLUP).
CREATE OR REPLACE TABLE mart_headcount_current AS
SELECT
    coalesce(division, 'All divisions') AS division,
    coalesce(grade_band, 'All grades') AS grade_band,
    count(*) AS headcount,
    round(sum(fte), 1) AS fte,
    round(100.0 * count(*) FILTER (WHERE gender = 'F') / count(*), 1) AS pct_female,
    round(100.0 * count(*) FILTER (WHERE fte < 1) / count(*), 1) AS pct_part_time,
    grouping(division, grade_band) AS rollup_level
FROM fact_headcount_monthly
WHERE month_start = (SELECT max(month_start) FROM fact_headcount_monthly)
GROUP BY ROLLUP (division, grade_band)
ORDER BY rollup_level, division, grade_band;

-- Recruitment funnel by division and source, with median days from opening to acceptance.
CREATE OR REPLACE TABLE mart_recruitment_funnel AS
SELECT
    coalesce(division, 'All divisions') AS division,
    coalesce(source, 'All sources') AS source,
    count(*) AS applications,
    count(screened_at) AS screened,
    count(interviewed_at) AS interviewed,
    count(offered_at) AS offered,
    count(accepted_at) AS accepted,
    count(started_at) AS started,
    round(100.0 * count(interviewed_at) / count(*), 1) AS interview_rate_pct,
    round(100.0 * count(accepted_at) / nullif(count(offered_at), 0), 1) AS offer_acceptance_pct,
    round(1000.0 * count(started_at) / count(*), 1) AS hires_per_1000_applications,
    median(days_to_accept) AS median_days_to_accept
FROM fact_recruitment
GROUP BY GROUPING SETS ((division, source), (division), (source), ())
ORDER BY division, source;

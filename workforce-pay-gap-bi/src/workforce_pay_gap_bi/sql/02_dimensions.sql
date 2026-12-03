-- Organisation hierarchy flattened with a recursive CTE: every unit gets its materialised
-- path (used for row-level security), its depth and the division/department above it.
CREATE OR REPLACE TABLE dim_org AS
WITH RECURSIVE walk AS (
    SELECT
        unit_id,
        parent_id,
        name,
        level,
        '/' || unit_id || '/' AS org_path,
        CAST(NULL AS VARCHAR) AS division,
        CAST(NULL AS VARCHAR) AS department
    FROM raw_org_units
    WHERE parent_id IS NULL
    UNION ALL
    SELECT
        c.unit_id,
        c.parent_id,
        c.name,
        c.level,
        p.org_path || c.unit_id || '/',
        CASE WHEN c.level = 1 THEN c.name ELSE p.division END,
        CASE WHEN c.level = 2 THEN c.name ELSE p.department END
    FROM raw_org_units AS c
    INNER JOIN walk AS p ON c.parent_id = p.unit_id
)
SELECT * FROM walk;

CREATE OR REPLACE TABLE dim_grade AS
SELECT
    grade,
    salary_min,
    salary_max,
    bonus_target,
    CAST(substr(grade, 2) AS INTEGER) AS grade_rank,
    CASE
        WHEN grade IN ('G1', 'G2', 'G3') THEN 'Frontline'
        WHEN grade IN ('G4', 'G5', 'G6') THEN 'Professional'
        ELSE 'Senior leadership'
    END AS grade_band
FROM raw_grades;

-- One row per calendar month.
CREATE OR REPLACE TABLE dim_month AS
SELECT
    CAST(m AS DATE) AS month_start,
    CAST(last_day(m) AS DATE) AS month_end,
    year(m) AS year,
    month(m) AS month,
    strftime(m, '%b %Y') AS label
FROM range(DATE '2022-01-01', DATE '2026-12-01', INTERVAL 1 MONTH) AS t (m);

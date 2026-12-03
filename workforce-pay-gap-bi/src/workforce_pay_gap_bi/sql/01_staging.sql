-- Staging: clean the HRIS event log.
-- 1. Exact re-sends (same employee, type, date and content) keep only the first copy.
-- 2. Corrections: several events of the same type for the same employee and effective date
--    mean someone re-keyed it; the most recently recorded version wins.
CREATE OR REPLACE TABLE stg_events AS
WITH deduped AS (
    SELECT *
    FROM raw_events
    QUALIFY row_number() OVER (
        PARTITION BY employee_id, event_type, effective_date, unit_id, grade,
                     annual_salary, fte, leave_reason
        ORDER BY recorded_at, event_id
    ) = 1
)
SELECT
    event_id,
    employee_id,
    event_type,
    CAST(effective_date AS DATE) AS effective_date,
    recorded_at,
    unit_id,
    grade,
    annual_salary,
    fte,
    leave_reason,
    requisition_id
FROM deduped
QUALIFY row_number() OVER (
    PARTITION BY employee_id, event_type, effective_date
    ORDER BY recorded_at DESC, event_id DESC
) = 1;

CREATE OR REPLACE TABLE stg_quality AS
SELECT
    (SELECT count(*) FROM raw_events) AS raw_events,
    (SELECT count(*) FROM stg_events) AS clean_events,
    (SELECT count(*) FROM raw_events) - (SELECT count(*) FROM stg_events) AS removed_events,
    (SELECT count(*) FROM raw_employees WHERE gender IS NULL OR gender NOT IN ('F', 'M'))
        AS employees_unknown_gender;

-- Employee dimension, slowly changing type 2, built from the cleaned event log.
-- Each event carries only what changed; state is carried forward with
-- last_value(... IGNORE NULLS). Several events on one day collapse to the day's final state,
-- applied in a fixed precedence (hire, then changes, then leave, then termination) so the
-- result never depends on the order rows happen to be stored in.
CREATE OR REPLACE TABLE dim_employee AS
WITH ordered AS (
    SELECT
        e.*,
        CASE
            WHEN event_type = 'TERMINATION' THEN 'left'
            WHEN event_type = 'LEAVE_START' THEN 'on leave'
            WHEN event_type IN ('HIRE', 'LEAVE_END') THEN 'active'
        END AS status_change,
        CASE event_type
            WHEN 'HIRE' THEN 0
            WHEN 'LEAVE_START' THEN 2
            WHEN 'LEAVE_END' THEN 2
            WHEN 'TERMINATION' THEN 3
            ELSE 1
        END AS precedence
    FROM stg_events AS e
),
carried AS (
    SELECT
        employee_id,
        effective_date,
        recorded_at,
        event_type,
        precedence,
        event_id,
        leave_reason,
        last_value(unit_id IGNORE NULLS) OVER w AS unit_id,
        last_value(grade IGNORE NULLS) OVER w AS grade,
        last_value(annual_salary IGNORE NULLS) OVER w AS annual_salary,
        last_value(fte IGNORE NULLS) OVER w AS fte,
        last_value(status_change IGNORE NULLS) OVER w AS status,
        min(CASE WHEN event_type = 'HIRE' THEN effective_date END) OVER (
            PARTITION BY employee_id
        ) AS hire_date
    FROM ordered
    WINDOW w AS (
        PARTITION BY employee_id ORDER BY effective_date, precedence, recorded_at, event_id
        ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
    )
),
daily AS (
    SELECT *
    FROM carried
    QUALIFY row_number() OVER (
        PARTITION BY employee_id, effective_date
        ORDER BY precedence DESC, recorded_at DESC, event_id DESC
    ) = 1
),
versions AS (
    SELECT
        d.*,
        effective_date AS valid_from,
        coalesce(
            lead(effective_date) OVER (PARTITION BY employee_id ORDER BY effective_date)
            - INTERVAL 1 DAY,
            DATE '9999-12-31'
        ) AS valid_to_ts
    FROM daily AS d
)
SELECT
    row_number() OVER (ORDER BY v.employee_id, v.valid_from) AS employee_sk,
    v.employee_id,
    CASE WHEN p.gender IN ('F', 'M') THEN p.gender ELSE 'Unknown' END AS gender,
    p.birth_date,
    v.hire_date,
    v.valid_from,
    CAST(v.valid_to_ts AS DATE) AS valid_to,
    v.valid_to_ts = DATE '9999-12-31' AS is_current,
    v.status,
    v.event_type AS change_reason,
    v.leave_reason,
    v.unit_id,
    o.division,
    o.department,
    o.org_path,
    v.grade,
    v.annual_salary,
    v.fte
FROM versions AS v
LEFT JOIN raw_employees AS p ON v.employee_id = p.employee_id
LEFT JOIN dim_org AS o ON v.unit_id = o.unit_id;

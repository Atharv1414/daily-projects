-- Periodic snapshot: who was employed at each month end, with their state at that moment.
-- A range join of month ends against SCD2 validity intervals.
CREATE OR REPLACE TABLE fact_headcount_monthly AS
SELECT
    m.month_start,
    m.month_end,
    e.employee_sk,
    e.employee_id,
    e.gender,
    e.division,
    e.department,
    e.unit_id,
    e.org_path,
    e.grade,
    g.grade_band,
    e.fte,
    e.annual_salary,
    e.status = 'on leave' AS on_leave,
    date_diff('month', e.hire_date, m.month_end) AS tenure_months,
    CASE
        WHEN date_diff('year', e.birth_date, m.month_end) < 25 THEN 'Under 25'
        WHEN date_diff('year', e.birth_date, m.month_end) < 40 THEN '25-39'
        WHEN date_diff('year', e.birth_date, m.month_end) < 55 THEN '40-54'
        ELSE '55 and over'
    END AS age_band
FROM dim_month AS m
INNER JOIN dim_employee AS e
    ON m.month_end BETWEEN e.valid_from AND e.valid_to
    AND e.status IN ('active', 'on leave')
LEFT JOIN dim_grade AS g ON e.grade = g.grade;

-- Transaction fact: every hire, leaver, promotion and transfer from the cleaned log (so two
-- movements on one day are both counted), with the organisation state on that day.
CREATE OR REPLACE TABLE fact_movements AS
SELECT
    s.event_id,
    s.employee_id,
    s.effective_date AS movement_date,
    date_trunc('month', s.effective_date) AS month_start,
    s.event_type AS movement,
    e.gender,
    e.division,
    e.org_path,
    e.grade,
    s.leave_reason,
    coalesce(s.leave_reason IN ('Resignation', 'Retirement'), FALSE) AS voluntary,
    date_diff('month', e.hire_date, s.effective_date) AS tenure_months
FROM stg_events AS s
INNER JOIN dim_employee AS e
    ON s.employee_id = e.employee_id
    AND s.effective_date BETWEEN e.valid_from AND e.valid_to
WHERE s.event_type IN ('HIRE', 'TERMINATION', 'PROMOTION', 'TRANSFER');

-- Payroll fact with the statutory "ordinary pay" and hourly rate.
-- Ordinary pay = basic pay + allowances (incl. shift premium); overtime and bonus excluded.
-- Hourly rate (Equality Act 2010 (Gender Pay Gap Information) Regulations 2017):
--   weekly pay = ordinary pay x 7 / days in the pay period; hourly = weekly pay / weekly hours.
-- Joiners and leavers are paid for part of the period, so the days they were employed are
-- used instead of the whole period; otherwise their hourly rate would be understated.
CREATE OR REPLACE TABLE fact_pay AS
SELECT
    p.employee_id,
    CAST(p.pay_period AS DATE) AS pay_period,
    p.period_days,
    p.days_employed,
    p.unit_id,
    o.division,
    o.org_path,
    p.grade,
    p.contract_hours,
    p.basic_pay,
    p.allowances,
    p.overtime_pay,
    p.bonus_pay,
    p.reduced_pay_leave,
    p.basic_pay + p.allowances AS ordinary_pay,
    (p.basic_pay + p.allowances) * 7.0 / p.days_employed / nullif(p.contract_hours, 0)
        AS hourly_rate
FROM raw_payroll AS p
LEFT JOIN dim_org AS o ON p.unit_id = o.unit_id;

-- Accumulating snapshot: one row per application, one date column per stage.
CREATE OR REPLACE TABLE fact_recruitment AS
SELECT
    a.application_id,
    a.requisition_id,
    r.division,
    o.org_path,
    a.source,
    a.candidate_gender,
    CAST(r.opened_on AS DATE) AS opened_on,
    CAST(a.applied_at AS DATE) AS applied_at,
    CAST(a.screened_at AS DATE) AS screened_at,
    CAST(a.interviewed_at AS DATE) AS interviewed_at,
    CAST(a.offered_at AS DATE) AS offered_at,
    CAST(a.accepted_at AS DATE) AS accepted_at,
    CAST(a.started_at AS DATE) AS started_at,
    a.withdrew,
    CASE
        WHEN a.started_at IS NOT NULL THEN 'Started'
        WHEN a.accepted_at IS NOT NULL THEN 'Accepted'
        WHEN a.offered_at IS NOT NULL THEN 'Offered'
        WHEN a.interviewed_at IS NOT NULL THEN 'Interviewed'
        WHEN a.screened_at IS NOT NULL THEN 'Screened'
        ELSE 'Applied'
    END AS furthest_stage,
    date_diff('day', r.opened_on, a.accepted_at) AS days_to_accept
FROM raw_applications AS a
INNER JOIN raw_requisitions AS r ON a.requisition_id = r.requisition_id
LEFT JOIN dim_org AS o ON r.unit_id = o.unit_id;

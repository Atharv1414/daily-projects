-- The current valuation's triangles with premium, one row per line, origin and development
-- quarter. Pivot with analyses/triangle_pivot.sql to see the familiar staircase.
select
    t.line_code,
    t.accident_q,
    a.accident_quarter,
    t.dev_q,
    t.calendar_q,
    t.is_latest_diagonal,
    {{ gbp('t.paid_pence') }} as paid_gbp,
    {{ gbp('t.case_outstanding_pence') }} as case_outstanding_gbp,
    {{ gbp('t.incurred_pence') }} as incurred_gbp,
    t.reported_claims,
    {{ gbp('p.earned_premium_pence') }} as earned_premium_gbp,
    t.incurred_pence / nullif(p.earned_premium_pence, 0) as incurred_loss_ratio
from {{ ref('int_triangle_cells') }} as t
inner join {{ ref('dim_accident_quarter') }} as a on t.accident_q = a.accident_q
left join {{ ref('stg_earned_premium') }} as p
    on t.line_code = p.line_code and t.accident_q = p.accident_q
where t.valuation = 'current'

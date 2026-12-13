-- Individual age-to-age (link) ratios: each origin's value at development k+1 over its value
-- at k. Cells with a zero or negative base (nothing paid yet, or recoveries exceeding payments)
-- have no defined ratio and are left out.
select
    a.valuation,
    a.valuation_q,
    a.line_code,
    a.measure,
    a.accident_q,
    a.dev_q,
    a.value_gbp as from_gbp,
    b.value_gbp as to_gbp,
    b.calendar_q as to_calendar_q,
    b.value_gbp / a.value_gbp as link_ratio
from {{ ref('int_triangle_long') }} as a
inner join {{ ref('int_triangle_long') }} as b
    on
        a.valuation = b.valuation
        and a.line_code = b.line_code
        and a.measure = b.measure
        and a.accident_q = b.accident_q
        and b.dev_q = a.dev_q + 1
where a.value_gbp > 0

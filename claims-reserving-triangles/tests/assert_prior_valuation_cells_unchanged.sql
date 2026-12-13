-- History is immutable: every cell the prior valuation saw must be identical in the current
-- valuation's triangle. A difference would mean back-dated transactions or a leaky as-at filter.
select
    p.line_code,
    p.accident_q,
    p.dev_q,
    p.incurred_pence as prior_incurred,
    c.incurred_pence as current_incurred
from {{ ref('int_triangle_cells') }} as p
inner join {{ ref('int_triangle_cells') }} as c
    on
        p.line_code = c.line_code
        and p.accident_q = c.accident_q
        and p.dev_q = c.dev_q
where
    p.valuation = 'prior'
    and c.valuation = 'current'
    and (p.incurred_pence <> c.incurred_pence or p.reported_claims <> c.reported_claims)

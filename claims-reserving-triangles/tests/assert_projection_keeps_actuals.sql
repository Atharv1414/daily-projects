-- The completed square must reproduce every observed cell exactly and only add future cells.
select
    s.*,
    t.value_gbp as actual_gbp
from {{ ref('int_projected_square') }} as s
inner join {{ ref('int_triangle_long') }} as t
    on
        s.valuation = t.valuation
        and s.line_code = t.line_code
        and s.measure = t.measure
        and s.accident_q = t.accident_q
        and s.dev_q = t.dev_q
where s.is_projected or s.value_gbp <> t.value_gbp

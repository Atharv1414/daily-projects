-- Chain-ladder ultimates per valuation, line, measure and origin: latest diagonal x CDF.
-- For the incurred measure the IBNR is ultimate - incurred; for paid, the indicated total
-- reserve is ultimate - paid. Both are kept so the two projections can be compared.
with latest as (
    select *
    from {{ ref('int_triangle_long') }}
    where is_latest_diagonal
)

select
    l.valuation,
    l.line_code,
    l.measure,
    l.accident_q,
    l.dev_q as age_q,
    l.value_gbp as latest_gbp,
    c.cdf_to_ultimate,
    1 / c.cdf_to_ultimate as share_developed,
    l.value_gbp * c.cdf_to_ultimate as ultimate_gbp,
    l.value_gbp * (c.cdf_to_ultimate - 1) as development_to_come_gbp
from latest as l
inner join {{ ref('int_cumulative_factors') }} as c
    on
        l.valuation = c.valuation
        and l.line_code = c.line_code
        and l.measure = c.measure
        and l.dev_q = c.dev_q
        and c.basis = 'selected'

-- Actual vs expected: the prior valuation's selected factors predicted how much each origin
-- would develop over the next ave_lookback_quarters quarters; the current triangle shows what
-- actually happened. A ratio well above 1 across origins (here, after the 2022-23 claims
-- inflation) means the factors are stale. Origins that did not exist at the prior valuation
-- are excluded; where the horizon runs past the prior triangle's oldest age, the projection
-- stops at that age.
with prior_square as (
    select *
    from {{ ref('int_projected_square') }}
    where valuation = 'prior' and basis = 'selected'
),

prior_latest as (
    select
        line_code,
        measure,
        accident_q,
        max(dev_q) filter (where not is_projected) as prior_age_q,
        max(dev_q) as prior_oldest
    from prior_square
    group by line_code, measure, accident_q
),

framed as (
    select
        l.*,
        least(l.prior_age_q + {{ var('ave_lookback_quarters') }}, l.prior_oldest) as target_age_q
    from prior_latest as l
)

select
    f.line_code,
    f.measure,
    f.accident_q,
    f.prior_age_q,
    f.target_age_q,
    s0.value_gbp as prior_value_gbp,
    s1.value_gbp - s0.value_gbp as expected_emergence_gbp,
    c.value_gbp - s0.value_gbp as actual_emergence_gbp,
    (c.value_gbp - s0.value_gbp) - (s1.value_gbp - s0.value_gbp) as surprise_gbp,
    (c.value_gbp - s0.value_gbp) / nullif(s1.value_gbp - s0.value_gbp, 0) as ave_ratio
from framed as f
inner join prior_square as s0
    on
        f.line_code = s0.line_code
        and f.measure = s0.measure
        and f.accident_q = s0.accident_q
        and f.prior_age_q = s0.dev_q
inner join prior_square as s1
    on
        f.line_code = s1.line_code
        and f.measure = s1.measure
        and f.accident_q = s1.accident_q
        and f.target_age_q = s1.dev_q
inner join {{ ref('int_triangle_long') }} as c
    on
        f.line_code = c.line_code
        and f.measure = c.measure
        and f.accident_q = c.accident_q
        and f.target_age_q = c.dev_q
        and c.valuation = 'current'
where f.target_age_q > f.prior_age_q

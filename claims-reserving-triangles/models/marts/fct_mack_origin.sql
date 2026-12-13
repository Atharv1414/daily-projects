-- Mack (1993) standard error of the chain-ladder reserve per origin, current valuation:
--   MSE_i = C_iK^2 * sum_{k >= age_i} sigma2_k / f_k^2 * (1 / C_ik + 1 / S_k)
-- with parameters from int_mack_parameters and C_ik the actual or projected cell of the
-- all-origin ('mack') projection. No tail: Mack's formula does not cover it.
with sigma as (
    select *
    from {{ ref('int_mack_parameters') }}
),

square as (
    select *
    from {{ ref('int_projected_square') }}
    where valuation = 'current' and basis = 'mack'
),

ages as (
    select
        line_code,
        measure,
        accident_q,
        max(dev_q) filter (where not is_projected) as age_q,
        max(dev_q) as oldest_dev,
        arg_max(value_gbp, dev_q) as ultimate_gbp,
        arg_max(value_gbp, dev_q) filter (where not is_projected) as latest_gbp
    from square
    group by line_code, measure, accident_q
),

terms as (
    select
        a.line_code,
        a.measure,
        a.accident_q,
        sum(s.sigma2_k / power(s.f_k, 2) * (1 / q.value_gbp + 1 / s.s_k)) as process_and_param
    from ages as a
    inner join square as q
        on
            a.line_code = q.line_code
            and a.measure = q.measure
            and a.accident_q = q.accident_q
            and a.age_q <= q.dev_q
    inner join sigma as s
        on q.line_code = s.line_code and q.measure = s.measure and q.dev_q = s.dev_q
    where q.value_gbp > 0
    group by a.line_code, a.measure, a.accident_q
)

select
    a.line_code,
    a.measure,
    a.accident_q,
    a.age_q,
    a.latest_gbp,
    a.ultimate_gbp as mack_ultimate_gbp,
    a.ultimate_gbp - a.latest_gbp as mack_reserve_gbp,
    sqrt(power(a.ultimate_gbp, 2) * coalesce(t.process_and_param, 0)) as mack_se_gbp,
    sqrt(power(a.ultimate_gbp, 2) * coalesce(t.process_and_param, 0))
    / nullif(a.ultimate_gbp - a.latest_gbp, 0) as mack_cv
from ages as a
left join terms as t
    on a.line_code = t.line_code and a.measure = t.measure and a.accident_q = t.accident_q

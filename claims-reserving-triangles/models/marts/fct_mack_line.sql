-- Mack standard error of the total reserve per line. Origins share the estimated factors, so
-- their errors are correlated; for each pair i < j (i the older origin) Mack adds
--   C_iK * C_jK * sum_{k >= age_i} (2 sigma2_k / f_k^2) / S_k
-- to the sum of the per-origin MSEs.
with sigma_filled as (
    select *
    from {{ ref('int_mack_parameters') }}
),

origins as (
    select *
    from {{ ref('fct_mack_origin') }}
),

pairs as (
    select
        i.line_code,
        i.measure,
        sum(
            i.mack_ultimate_gbp * j.mack_ultimate_gbp
            * (
                select coalesce(sum(2 * s.sigma2_k / power(s.f_k, 2) / s.s_k), 0)
                from sigma_filled as s
                where
                    s.line_code = i.line_code
                    and s.measure = i.measure
                    and s.dev_q >= i.age_q
            )
        ) as covariance
    from origins as i
    inner join origins as j
        on
            i.line_code = j.line_code
            and i.measure = j.measure
            and i.accident_q < j.accident_q
    group by i.line_code, i.measure
)

select
    o.line_code,
    o.measure,
    sum(o.mack_reserve_gbp) as mack_reserve_gbp,
    sqrt(sum(power(o.mack_se_gbp, 2)) + coalesce(any_value(p.covariance), 0)) as mack_se_gbp,
    sqrt(sum(power(o.mack_se_gbp, 2)) + coalesce(any_value(p.covariance), 0))
    / nullif(sum(o.mack_reserve_gbp), 0) as mack_cv,
    sqrt(sum(power(o.mack_se_gbp, 2))) as se_if_independent_gbp
from origins as o
left join pairs as p on o.line_code = p.line_code and o.measure = p.measure
group by o.line_code, o.measure

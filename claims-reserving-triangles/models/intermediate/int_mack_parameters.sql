-- Mack (1993) parameters per line, measure and development quarter, current valuation:
--   f_k      all-origin volume-weighted factor
--   S_k      sum of C_ik over the origins used to estimate f_k
--   sigma2_k sum_i C_ik (F_ik - f_k)^2 / (n_k - 1), and for the last age (one ratio) Mack's
--            extrapolation min(s_{k-1}^4 / s_{k-2}^2, s_{k-2}^2, s_{k-1}^2)
with raw as (
    select
        f.line_code,
        f.measure,
        f.dev_q,
        f.vw_all as f_k,
        sum(r.from_gbp) as s_k,
        count(*) as n_k,
        sum(r.from_gbp * power(r.link_ratio - f.vw_all, 2))
        / nullif(count(*) - 1, 0) as sigma2_raw
    from {{ ref('int_development_factors') }} as f
    inner join {{ ref('int_link_ratios') }} as r
        on
            f.valuation = r.valuation
            and f.line_code = r.line_code
            and f.measure = r.measure
            and f.dev_q = r.dev_q
    where f.valuation = 'current'
    group by f.line_code, f.measure, f.dev_q, f.vw_all
)

select
    line_code,
    measure,
    dev_q,
    f_k,
    s_k,
    n_k,
    sigma2_raw is null as sigma2_extrapolated,
    coalesce(
        sigma2_raw,
        least(
            power(lag(sigma2_raw, 1) over w, 2) / nullif(lag(sigma2_raw, 2) over w, 0),
            lag(sigma2_raw, 2) over w,
            lag(sigma2_raw, 1) over w
        ),
        0
    ) as sigma2_k
from raw
window w as (partition by line_code, measure order by dev_q)

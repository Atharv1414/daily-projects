-- The reserving pack's headline table: one row per line plus a total (ROLLUP). Reserve =
-- selected ultimate - paid; IBNR = selected ultimate - incurred. The Mack coefficient of
-- variation (incurred basis, correlated across origins) is applied to the selected reserve,
-- and a lognormal with that mean and CV gives the 75th percentile often used as a prudent
-- booking point. The total's standard error assumes lines are independent.
with lines as (
    select
        s.line_code,
        sum(s.earned_premium_gbp) as earned_premium_gbp,
        sum(s.paid_gbp) as paid_gbp,
        sum(s.case_outstanding_gbp) as case_outstanding_gbp,
        sum(s.incurred_gbp) as incurred_gbp,
        sum(s.selected_ultimate_gbp) as selected_ultimate_gbp,
        sum(s.cl_incurred_ultimate_gbp) as cl_incurred_ultimate_gbp,
        sum(s.bf_ultimate_gbp) as bf_ultimate_gbp,
        count(*) filter (where s.selected_method = 'bornhuetter_ferguson') as origins_on_bf
    from {{ ref('fct_reserve_selection') }} as s
    group by s.line_code
),

with_mack as (
    select
        l.*,
        l.selected_ultimate_gbp - l.paid_gbp as reserve_gbp,
        l.selected_ultimate_gbp - l.incurred_gbp as ibnr_gbp,
        m.mack_cv,
        m.mack_cv * (l.selected_ultimate_gbp - l.paid_gbp) as reserve_se_gbp
    from lines as l
    inner join {{ ref('fct_mack_line') }} as m
        on l.line_code = m.line_code and m.measure = 'incurred'
),

rolled as (
    select
        coalesce(line_code, 'all_lines') as line_code,
        grouping(line_code) = 1 as is_total,
        sum(earned_premium_gbp) as earned_premium_gbp,
        sum(paid_gbp) as paid_gbp,
        sum(case_outstanding_gbp) as case_outstanding_gbp,
        sum(ibnr_gbp) as ibnr_gbp,
        sum(reserve_gbp) as reserve_gbp,
        sum(selected_ultimate_gbp) as selected_ultimate_gbp,
        sum(cl_incurred_ultimate_gbp) as cl_incurred_ultimate_gbp,
        sum(bf_ultimate_gbp) as bf_ultimate_gbp,
        sqrt(sum(power(reserve_se_gbp, 2))) as reserve_se_gbp,
        sum(origins_on_bf) as origins_on_bf
    from with_mack
    group by rollup(line_code)
)

select
    *,
    selected_ultimate_gbp / earned_premium_gbp as ultimate_loss_ratio,
    reserve_se_gbp / reserve_gbp as reserve_cv,
    -- Lognormal 75th percentile with the reserve as mean: sigma^2 = ln(1 + cv^2).
    exp(
        ln(reserve_gbp) - ln(1 + power(reserve_se_gbp / reserve_gbp, 2)) / 2
        + 0.6745 * sqrt(ln(1 + power(reserve_se_gbp / reserve_gbp, 2)))
    ) as reserve_p75_gbp
from rolled

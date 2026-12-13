-- Bornhuetter-Ferguson and Benktander ultimates. BF trusts the plan loss ratio for the part of
-- the claim cost not yet developed: ultimate = latest + (1 - 1/CDF) x prior LR x premium.
-- Benktander repeats that once using the BF ultimate as the prior, which moves it a step
-- towards chain ladder. Both are far more stable than chain ladder for immature origins, where
-- one large early claim would otherwise be multiplied by a big CDF.
-- Cape Cod (Stanard-Buhlmann) uses the same blend but estimates the prior loss ratio from the
-- data: sum of reported / sum of "used-up" premium (premium x share developed) over the latest
-- 12 origins, so a stale plan figure cannot bias it.
with cape_cod as (
    select
        cl.valuation,
        cl.line_code,
        cl.measure,
        sum(cl.latest_gbp) / sum(p.earned_premium_pence / 100.0 * cl.share_developed)
            as cape_cod_loss_ratio
    from {{ ref('fct_chain_ladder') }} as cl
    inner join {{ ref('stg_earned_premium') }} as p
        on cl.line_code = p.line_code and cl.accident_q = p.accident_q
    inner join {{ ref('int_valuations') }} as v on cl.valuation = v.valuation
    where cl.accident_q > v.valuation_q - 12
    group by cl.valuation, cl.line_code, cl.measure
)

select
    cl.valuation,
    cl.line_code,
    cl.measure,
    cl.accident_q,
    cl.age_q,
    cl.latest_gbp,
    cl.cdf_to_ultimate,
    cl.share_developed,
    p.earned_premium_pence / 100.0 as earned_premium_gbp,
    d.prior_loss_ratio,
    d.prior_loss_ratio * p.earned_premium_pence / 100.0 as prior_ultimate_gbp,
    cl.latest_gbp
    + (1 - cl.share_developed) * d.prior_loss_ratio * p.earned_premium_pence / 100.0
        as bf_ultimate_gbp,
    cl.latest_gbp
    + (1 - cl.share_developed)
    * (
        cl.latest_gbp
        + (1 - cl.share_developed) * d.prior_loss_ratio * p.earned_premium_pence / 100.0
    ) as benktander_ultimate_gbp,
    cc.cape_cod_loss_ratio,
    cl.latest_gbp
    + (1 - cl.share_developed) * cc.cape_cod_loss_ratio * p.earned_premium_pence / 100.0
        as cape_cod_ultimate_gbp,
    cl.ultimate_gbp as chain_ladder_ultimate_gbp
from {{ ref('fct_chain_ladder') }} as cl
inner join cape_cod as cc
    on cl.valuation = cc.valuation and cl.line_code = cc.line_code and cl.measure = cc.measure
inner join {{ ref('dim_line_of_business') }} as d on cl.line_code = d.line_code
inner join {{ ref('stg_earned_premium') }} as p
    on cl.line_code = p.line_code and cl.accident_q = p.accident_q

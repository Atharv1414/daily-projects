-- Earned premium per line and accident quarter, priced for a target loss ratio on the expected
-- claim cost of that quarter (claim count share x mean severity x inflation), plus a little
-- rating noise. The book grows slowly, but the claims universe is uniform in time, so premium
-- tracks expected claims rather than exposure growth.
with quarters as (
    select range as accident_q
    from range(0, {{ valuation_quarter() }} + 1)
),

lines as (
    select
        v.line_code,
        v.share,
        v.median_gbp,
        v.sigma,
        v.target_loss_ratio
    from (
        values
        ('motor_own_damage', 0.45, 2200, 0.8, 0.70),
        ('motor_bodily_injury', 0.15, 9000, 1.1, 0.74),
        ('home_buildings', 0.20, 3800, 1.0, 0.62),
        ('home_contents', 0.20, 900, 0.7, 0.58)
    ) as v (line_code, share, median_gbp, sigma, target_loss_ratio)
),

days as (
    select date_diff('day', date '2021-01-01', cast('{{ var("valuation_date") }}' as date)) as n
),

grid as (
    select
        l.line_code,
        q.accident_q,
        l.share * {{ var('claim_count') }} * 91.3 / d.n as expected_claims,
        l.median_gbp * exp(l.sigma * l.sigma / 2) as mean_gbp_2021,
        l.target_loss_ratio,
        cast(
            date '2021-01-01' + to_months(cast(q.accident_q * 3 + 1 as integer)) as date
        ) as mid_month
    from lines as l
    cross join quarters as q
    cross join days as d
)

select
    g.line_code,
    g.accident_q,
    cast(
        round(
            g.expected_claims * g.mean_gbp_2021 * i.claims_index / g.target_loss_ratio * 100
            * (0.97 + 0.06 * {{ unit_random("g.line_code || g.accident_q", 'premium') }})
        ) as bigint
    ) as earned_premium_pence
from grid as g
inner join {{ ref('gen_claims_index') }} as i on g.mid_month = i.month_start

-- Hindsight test, only possible because the data is simulated: the true ultimate of every
-- origin is the total it will ever pay, including claims not yet reported at the valuation
-- date. Each method's estimate is scored against it. Real reserving teams approximate this by
-- re-running old valuations years later.
with truth as (
    select
        line_code,
        accident_q,
        sum(paid_pence) / 100.0 as true_ultimate_gbp
    from {{ ref('stg_claim_transactions') }}
    where accident_q <= {{ valuation_quarter() }}
    group by line_code, accident_q
),

estimates as (
    select
        s.line_code,
        s.accident_q,
        s.accident_year,
        s.share_developed,
        s.incurred_gbp,
        s.selected_method,
        m.method,
        m.estimate_gbp
    from {{ ref('fct_reserve_selection') }} as s
    cross join lateral (
        values
        ('chain_ladder_incurred', s.cl_incurred_ultimate_gbp),
        ('chain_ladder_paid', s.cl_paid_ultimate_gbp),
        ('bornhuetter_ferguson', s.bf_ultimate_gbp),
        ('benktander', s.benktander_ultimate_gbp),
        ('cape_cod', s.cape_cod_ultimate_gbp),
        ('selected', s.selected_ultimate_gbp)
    ) as m (method, estimate_gbp)
)

select
    e.line_code,
    e.accident_q,
    e.accident_year,
    e.share_developed,
    e.selected_method,
    e.method,
    e.estimate_gbp,
    t.true_ultimate_gbp,
    e.estimate_gbp - t.true_ultimate_gbp as error_gbp,
    (e.estimate_gbp - t.true_ultimate_gbp) / nullif(t.true_ultimate_gbp, 0) as error_pct,
    t.true_ultimate_gbp - e.incurred_gbp as true_ibnr_gbp
from estimates as e
inner join truth as t on e.line_code = t.line_code and e.accident_q = t.accident_q

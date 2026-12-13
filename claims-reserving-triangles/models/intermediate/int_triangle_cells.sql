-- Cumulative development triangles as at each valuation, in long form: one row per valuation,
-- line, accident quarter (origin) and development quarter (1 = the accident quarter itself).
-- A full grid is generated first so that quarters with no movement still carry the running
-- total forward; cells beyond the valuation diagonal never exist.
with lines as (
    select distinct line_code from {{ ref('stg_claims') }}
),

grid as (
    select
        v.valuation,
        v.valuation_q,
        l.line_code,
        o.range as accident_q,
        d.range as dev_q,
        o.range + d.range - 1 as calendar_q
    from {{ ref('int_valuations') }} as v
    cross join lines as l
    cross join range(0, {{ valuation_quarter() }} + 1) as o
    cross join range(1, {{ valuation_quarter() }} + 2) as d
    where o.range <= v.valuation_q and o.range + d.range - 1 <= v.valuation_q
),

joined as (
    select
        g.*,
        coalesce(m.paid_pence, 0) as paid_movement,
        coalesce(m.case_movement_pence, 0) as case_movement,
        coalesce(m.reported_claims, 0) as reported_movement
    from grid as g
    left join {{ ref('int_claim_movements') }} as m
        on
            g.line_code = m.line_code
            and g.accident_q = m.accident_q
            and g.calendar_q = m.calendar_q
),

cumulative as (
    select
        valuation,
        valuation_q,
        line_code,
        accident_q,
        dev_q,
        calendar_q,
        sum(paid_movement) over w as paid_pence,
        sum(case_movement) over w as case_outstanding_pence,
        sum(reported_movement) over w as reported_claims
    from joined
    window w as (
        partition by valuation, line_code, accident_q
        order by dev_q
        rows between unbounded preceding and current row
    )
)

select
    *,
    paid_pence + case_outstanding_pence as incurred_pence,
    calendar_q = valuation_q as is_latest_diagonal
from cumulative

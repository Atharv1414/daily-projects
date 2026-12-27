-- The work list and the bill of the latest run must add up to the same difference.
with latest as (
    select
        settlement_date,
        max_by(run_code, run_order) as run_code
    from {{ ref('int_run_calendar') }}
    group by settlement_date
),

claimed as (
    select sum(overcharged_gbp) as gbp from {{ ref('mart_claims') }}
),

settled as (
    select sum(settlement.overcharged_gbp) as gbp
    from {{ ref('fct_settlement') }} as settlement
    inner join latest
        on
            settlement.settlement_date = latest.settlement_date
            and settlement.run_code = latest.run_code
)

select
    claimed.gbp as claimed_gbp,
    settled.gbp as settled_gbp
from claimed
cross join settled
where abs(claimed.gbp - settled.gbp) > 0.05

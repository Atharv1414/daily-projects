-- The difference on the bill, less the causes found meter by meter. Nothing should be left over.
with billed as (
    select
        settlement_date,
        run_code,
        sum(overcharged_gbp) as overcharged_gbp
    from {{ ref('fct_settlement') }}
    group by settlement_date, run_code
),

explained as (
    select
        settlement_date,
        run_code,
        sum(overcharged_gbp) as overcharged_gbp
    from {{ ref('fct_difference') }}
    group by settlement_date, run_code
)

select
    billed.settlement_date,
    billed.run_code,
    billed.overcharged_gbp as billed_gbp,
    coalesce(explained.overcharged_gbp, 0) as explained_gbp,
    billed.overcharged_gbp - coalesce(explained.overcharged_gbp, 0) as unexplained_gbp
from billed
left join explained
    on
        billed.settlement_date = explained.settlement_date
        and billed.run_code = explained.run_code

-- Bought in advance against charged in the latest run. Being short costs the system price, being
-- long earns it.
with latest as (
    select settlement.*
    from {{ ref('fct_settlement') }} as settlement
    inner join {{ ref('int_run_calendar') }} as runs
        on
            settlement.settlement_date = runs.settlement_date
            and settlement.run_code = runs.run_code
    qualify runs.run_order = max(runs.run_order) over (partition by settlement.settlement_date)
),

periods as (
    select
        latest.settlement_date,
        latest.period_no,
        any_value(latest.run_code) as run_code,
        any_value(latest.system_price_gbp_per_mwh) as price,
        any_value(contracts.contracted_mwh) as contracted_mwh,
        sum(latest.charged_mwh) as charged_mwh,
        sum(latest.shadow_mwh) as shadow_mwh
    from latest
    inner join {{ ref('raw_contracts') }} as contracts
        on
            latest.settlement_date = contracts.settlement_date
            and latest.period_no = contracts.period_no
    group by latest.settlement_date, latest.period_no
)

select
    settlement_date,
    any_value(run_code) as run_code,
    sum(contracted_mwh) as contracted_mwh,
    sum(charged_mwh) as charged_mwh,
    sum(shadow_mwh) as shadow_mwh,
    sum((charged_mwh - contracted_mwh) * price) as imbalance_cost_gbp,
    sum((shadow_mwh - contracted_mwh) * price) as correct_imbalance_cost_gbp,
    max(price) as highest_price_gbp_per_mwh
from periods
group by settlement_date

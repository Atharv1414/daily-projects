-- One row per region, half-hour and run: what we were charged for and what we make it.
with ours as (
    select
        inputs.settlement_date,
        inputs.run_code,
        inputs.region_code,
        rates.period_no,
        sum(coalesce(readings.kwh, estimates.kwh)) as metered_kwh,
        sum(coalesce(readings.kwh, estimates.kwh) * rates.mwh_per_kwh) as shadow_mwh
    from {{ ref('int_shadow_inputs') }} as inputs
    inner join {{ ref('int_rates') }} as rates
        on
            inputs.settlement_date = rates.settlement_date
            and inputs.run_code = rates.run_code
            and inputs.region_code = rates.region_code
            and inputs.loss_class = rates.loss_class
    inner join {{ ref('stg_estimates') }} as estimates
        on
            inputs.meter_id = estimates.meter_id
            and inputs.settlement_date = estimates.settlement_date
            and rates.period_no = estimates.period_no
    left join {{ ref('stg_readings') }} as readings
        on
            inputs.file_id = readings.file_id
            and rates.period_no = readings.period_no
    group by inputs.settlement_date, inputs.run_code, inputs.region_code, rates.period_no
)

select
    ours.settlement_date,
    ours.run_code,
    ours.region_code,
    ours.period_no,
    ours.metered_kwh,
    ours.shadow_mwh,
    bill.allocated_mwh as charged_mwh,
    prices.system_price_gbp_per_mwh,
    bill.allocated_mwh - ours.shadow_mwh as overcharged_mwh,
    (bill.allocated_mwh - ours.shadow_mwh) * prices.system_price_gbp_per_mwh as overcharged_gbp
from ours
inner join {{ ref('raw_settlement_statement') }} as bill
    on
        ours.settlement_date = bill.settlement_date
        and ours.run_code = bill.run_code
        and ours.region_code = bill.region_code
        and ours.period_no = bill.period_no
inner join {{ ref('raw_system_prices') }} as prices
    on
        ours.settlement_date = prices.settlement_date
        and ours.period_no = prices.period_no

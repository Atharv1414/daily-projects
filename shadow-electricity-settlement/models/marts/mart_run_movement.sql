-- Why does the bill for the same day change from run to run? Our own calculation, so agent mistakes
-- play no part. Steps in order: better reads, new loss factors, new regional correction.
-- Only days that have reached both runs are compared.
with meter_periods as (
    select
        inputs.settlement_date,
        runs.run_order,
        inputs.meter_id,
        rates.period_no,
        inputs.file_id,
        coalesce(readings.kwh, estimates.kwh) as kwh,
        rates.loss_factor,
        rates.correction_factor,
        rates.system_price_gbp_per_mwh as price
    from {{ ref('int_shadow_inputs') }} as inputs
    inner join {{ ref('settlement_runs') }} as runs on inputs.run_code = runs.run_code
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
),

daily as (
    select
        earlier.settlement_date,
        later.run_order,
        sum(
            {{ allocated_mwh('earlier.kwh', 'earlier.loss_factor', 'earlier.correction_factor') }}
            * earlier.price
        ) as from_gbp,
        sum({{ allocated_mwh(
            '(later.kwh - earlier.kwh)', 'earlier.loss_factor', 'earlier.correction_factor'
        ) }} * earlier.price) filter (where earlier.file_id is null) as estimates_replaced_gbp,
        sum({{ allocated_mwh(
            '(later.kwh - earlier.kwh)', 'earlier.loss_factor', 'earlier.correction_factor'
        ) }} * earlier.price) filter (where earlier.file_id is not null) as reads_corrected_gbp,
        sum({{ allocated_mwh(
            'later.kwh', '(later.loss_factor - earlier.loss_factor)', 'earlier.correction_factor'
        ) }} * earlier.price) as loss_factors_gbp,
        sum({{ allocated_mwh(
            'later.kwh', 'later.loss_factor', '(later.correction_factor - earlier.correction_factor)'
        ) }} * earlier.price) as regional_correction_gbp,
        sum(
            {{ allocated_mwh('later.kwh', 'later.loss_factor', 'later.correction_factor') }}
            * later.price
        ) as to_gbp
    from meter_periods as earlier
    inner join meter_periods as later
        on
            earlier.settlement_date = later.settlement_date
            and earlier.meter_id = later.meter_id
            and earlier.period_no = later.period_no
            and earlier.run_order + 1 = later.run_order
    group by earlier.settlement_date, later.run_order
)

select
    to_run.run_order,
    from_run.run_code as from_run,
    to_run.run_code as to_run,
    count(*) as days,
    sum(daily.from_gbp) as from_gbp,
    coalesce(sum(daily.estimates_replaced_gbp), 0) as estimates_replaced_gbp,
    coalesce(sum(daily.reads_corrected_gbp), 0) as reads_corrected_gbp,
    sum(daily.loss_factors_gbp) as loss_factors_gbp,
    sum(daily.regional_correction_gbp) as regional_correction_gbp,
    sum(daily.to_gbp) as to_gbp
from daily
inner join {{ ref('settlement_runs') }} as to_run on daily.run_order = to_run.run_order
inner join {{ ref('settlement_runs') }} as from_run on daily.run_order = from_run.run_order + 1
group by to_run.run_order, from_run.run_code, to_run.run_code

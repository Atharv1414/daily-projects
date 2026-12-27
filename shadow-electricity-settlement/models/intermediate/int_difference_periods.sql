-- Both versions of each disagreement per half-hour. A side that does not list the meter has 0 kWh.
with sides as (
    select
        differences.*,
        registrations.region_code,
        periods.period_no,
        case
            when not differences.is_ours then 0
            when differences.our_file_id is null then estimates.kwh
            else our_readings.kwh
        end as our_kwh,
        case
            when not differences.is_charged then 0
            when differences.charged_file_id is null then estimates.kwh
            else charged_readings.kwh
        end as charged_kwh
    from {{ ref('int_detail_differences') }} as differences
    inner join {{ ref('raw_registrations') }} as registrations
        on differences.meter_id = registrations.meter_id
    inner join {{ ref('sim_periods') }} as periods
        on differences.settlement_date = periods.settlement_date
    inner join {{ ref('stg_estimates') }} as estimates
        on
            differences.meter_id = estimates.meter_id
            and differences.settlement_date = estimates.settlement_date
            and periods.period_no = estimates.period_no
    left join {{ ref('stg_readings') }} as our_readings
        on
            differences.our_file_id = our_readings.file_id
            and periods.period_no = our_readings.period_no
    left join {{ ref('stg_readings') }} as charged_readings
        on
            differences.charged_file_id = charged_readings.file_id
            and periods.period_no = charged_readings.period_no
)

select
    sides.settlement_date,
    sides.run_code,
    sides.meter_id,
    sides.period_no,
    sides.is_ours,
    sides.is_charged,
    sides.our_file_id,
    sides.charged_file_id,
    sides.our_kwh,
    sides.charged_kwh,
    -- A side that does not list the meter has no class of its own, so it borrows the other's.
    coalesce(our_rates.mwh_per_kwh, charged_rates.mwh_per_kwh) as our_mwh_per_kwh,
    coalesce(charged_rates.mwh_per_kwh, our_rates.mwh_per_kwh) as charged_mwh_per_kwh,
    coalesce(our_rates.system_price_gbp_per_mwh, charged_rates.system_price_gbp_per_mwh)
        as system_price_gbp_per_mwh
from sides
left join {{ ref('int_rates') }} as our_rates
    on
        sides.settlement_date = our_rates.settlement_date
        and sides.run_code = our_rates.run_code
        and sides.region_code = our_rates.region_code
        and sides.our_loss_class = our_rates.loss_class
        and sides.period_no = our_rates.period_no
left join {{ ref('int_rates') }} as charged_rates
    on
        sides.settlement_date = charged_rates.settlement_date
        and sides.run_code = charged_rates.run_code
        and sides.region_code = charged_rates.region_code
        and sides.charged_loss_class = charged_rates.loss_class
        and sides.period_no = charged_rates.period_no

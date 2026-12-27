-- Everything a kilowatt-hour is multiplied by, per region, loss class, half-hour and run.
select
    corrections.settlement_date,
    corrections.run_code,
    corrections.region_code,
    losses.loss_class,
    corrections.period_no,
    losses.loss_factor,
    corrections.correction_factor,
    prices.system_price_gbp_per_mwh,
    {{ allocated_mwh('1', 'losses.loss_factor', 'corrections.correction_factor') }} as mwh_per_kwh,
    {{ allocated_mwh('1', 'losses.loss_factor', 'corrections.correction_factor') }}
    * prices.system_price_gbp_per_mwh as gbp_per_kwh
from {{ ref('raw_correction_factors') }} as corrections
inner join {{ ref('sim_periods') }} as periods
    on
        corrections.settlement_date = periods.settlement_date
        and corrections.period_no = periods.period_no
inner join {{ ref('int_loss_factors') }} as losses
    on
        corrections.settlement_date = losses.settlement_date
        and corrections.run_code = losses.run_code
        and losses.band = {{ loss_band('periods.local_hour') }}
inner join {{ ref('raw_system_prices') }} as prices
    on
        corrections.settlement_date = prices.settlement_date
        and corrections.period_no = prices.period_no

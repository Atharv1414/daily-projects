-- Our own volume against what customers really used, which only the generator knows. By the last
-- run it must be within half a percent, and no run may be further away than the first.
with truth as (
    select
        half_hours.settlement_date,
        sum(half_hours.kwh) as true_kwh
    from {{ ref('sim_half_hours') }} as half_hours
    inner join {{ ref('sim_meters') }} as meters
        on
            half_hours.meter_id = meters.meter_id
            and half_hours.settlement_date >= meters.supply_from
            and (meters.supply_to is null or half_hours.settlement_date < meters.supply_to)
    group by half_hours.settlement_date
),

ours as (
    select
        settlement_date,
        run_code,
        sum(metered_kwh) as our_kwh
    from {{ ref('fct_settlement') }}
    group by settlement_date, run_code
),

errors as (
    select
        ours.run_code,
        sum(abs(ours.our_kwh - truth.true_kwh)) / sum(truth.true_kwh) as error_share
    from ours
    inner join truth on ours.settlement_date = truth.settlement_date
    group by ours.run_code
),

first_run as (
    select error_share from errors
    where run_code = 'II'
)

select errors.*
from errors
cross join first_run
where
    errors.error_share > first_run.error_share
    or (errors.run_code = 'RF' and errors.error_share > 0.005)

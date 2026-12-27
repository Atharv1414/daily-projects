-- Where an engineer's visit pays: meters whose missing reads leave the most energy on estimates in
-- the latest run, ranked, with a running share.
with latest as (
    select inputs.*
    from {{ ref('int_shadow_inputs') }} as inputs
    qualify row_number() over (
        partition by inputs.meter_id, inputs.settlement_date order by inputs.run_on desc
    ) = 1
),

estimated as (
    select
        latest.meter_id,
        count(*) as estimated_days,
        sum(energy.kwh) as estimated_kwh
    from latest
    inner join {{ ref('int_meter_day_energy') }} as energy
        on
            latest.meter_id = energy.meter_id
            and latest.settlement_date = energy.settlement_date
            and energy.file_id is null
    where latest.file_id is null
    group by latest.meter_id
)

select
    row_number() over (order by estimated_kwh desc, meter_id asc) as priority,
    meter_id,
    estimated_days,
    estimated_kwh,
    sum(estimated_kwh) over (
        order by estimated_kwh desc, meter_id asc rows unbounded preceding
    ) / sum(estimated_kwh) over () as running_share
from estimated

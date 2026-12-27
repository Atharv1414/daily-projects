-- Our own customer book. The assumed yearly use is what the last bill suggested, so it is off by up
-- to 25% either way, and a little high on average.
select
    meter_id,
    region_code,
    loss_class,
    profile,
    supply_from,
    supply_to,
    round(true_annual_kwh * (0.79 + 0.5 * {{ rnd('meter_id', "'assumed'") }})) as assumed_annual_kwh
from {{ ref('sim_meters') }}

-- How far each kind of delay travels. The multiplier is total delay caused (on the sector
-- where it started plus every later sector of that aircraft's day) per minute of root delay.
-- Early-morning roots have the whole day ahead of them to spread.
with roots as (
    select
        root_flight_id,
        any_value(root_cause) as root_cause,
        any_value(root_dep_hour_local) as root_hour,
        sum(minutes) filter (where hops = 0 or (root_cause like 'en-route%' and hops = 1))
            as root_minutes,
        sum(minutes) as total_minutes,
        max(hops) as sectors_reached
    from {{ ref('int_delay_attribution') }}
    group by root_flight_id, root_cause
),

banded as (
    select
        *,
        case
            when root_hour < 9 then '1. before 09:00'
            when root_hour < 12 then '2. 09:00-11:59'
            when root_hour < 15 then '3. 12:00-14:59'
            when root_hour < 18 then '4. 15:00-17:59'
            else '5. 18:00 and later'
        end as root_time_band
    from roots
    where root_minutes > 0
)

select
    coalesce(root_cause, 'ALL') as root_cause,
    coalesce(root_time_band, 'ALL') as root_time_band,
    count(*) as root_events,
    round(sum(root_minutes), 0) as root_minutes,
    round(sum(total_minutes) - sum(root_minutes), 0) as knock_on_minutes,
    round(sum(total_minutes) / sum(root_minutes), 2) as delay_multiplier,
    round(avg(sectors_reached), 2) as avg_later_sectors_hit
from banded
group by cube(root_cause, root_time_band)

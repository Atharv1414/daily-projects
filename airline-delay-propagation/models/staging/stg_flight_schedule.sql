-- Published schedule with local times converted to UTC (BST-aware).
with source as (
    select * from {{ ref('raw_flight_schedule') }}
),

converted as (
    select
        *,
        {{ local_to_utc('flight_date', hhmm_to_minutes('sched_dep_local')) }} as sched_out_utc,
        {{ local_to_utc('flight_date', hhmm_to_minutes('sched_arr_local')) }} as sched_in_raw_utc
    from source
)

select
    flight_id,
    flight_date,
    flight_no,
    rotation_id,
    -- every rotation starts and ends at the aircraft's base
    first_value(origin) over (
        partition by rotation_id, flight_date order by sched_out_utc
    ) as base,
    origin,
    destination,
    origin || '-' || destination as route,
    planned_tail,
    aircraft_type,
    distance_km,
    sched_dep_local,
    sched_arr_local,
    sched_out_utc,
    -- an arrival clock time earlier than departure means the flight lands after midnight
    case
        when sched_in_raw_utc < sched_out_utc then sched_in_raw_utc + interval 1 day
        else sched_in_raw_utc
    end as sched_in_utc,
    status = 'CANCELLED' as is_cancelled,
    cancel_reason,
    cancel_notice_hours
from converted

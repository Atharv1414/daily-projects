-- The published schedule as the operations system exports it: local wall-clock times as text,
-- the planned tail, the rotation (line of flying) and the cancellation decision with its
-- notice period.
select
    flight_id,
    flight_date,
    flight_no,
    line_id as rotation_id,
    origin,
    destination,
    tail as planned_tail,
    aircraft_type,
    distance_km,
    strftime({{ utc_to_local('sched_out_utc') }}, '%H:%M') as sched_dep_local,
    strftime({{ utc_to_local('sched_in_utc') }}, '%H:%M') as sched_arr_local,
    case when cancel_reason is null then 'SCHEDULED' else 'CANCELLED' end as status,
    cancel_reason,
    cancel_notice_hours
from {{ ref('gen_flight_plan') }}

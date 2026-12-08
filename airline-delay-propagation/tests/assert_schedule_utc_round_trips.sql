-- Local HH:MM text converted back to UTC must equal the instant the schedule was generated
-- from, on both sides of the BST changes.
select
    s.flight_id,
    s.sched_out_utc,
    g.sched_out_utc as generated_out_utc
from {{ ref('stg_flight_schedule') }} as s
inner join {{ ref('gen_flight_plan') }} as g on s.flight_id = g.flight_id
where s.sched_out_utc <> g.sched_out_utc or s.sched_in_utc <> g.sched_in_utc

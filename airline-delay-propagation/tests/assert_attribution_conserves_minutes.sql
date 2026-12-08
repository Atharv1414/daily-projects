-- Every minute of departure delay is attributed to exactly one root: per sector, the
-- attributed minutes sum to the departure delay.
with attributed as (
    select
        flight_id,
        sum(minutes) as minutes
    from {{ ref('int_delay_attribution') }}
    group by flight_id
)

select
    r.flight_id,
    r.dep_delay_pos_min,
    a.minutes
from {{ ref('int_rotations') }} as r
left join attributed as a on r.flight_id = a.flight_id
where abs(coalesce(a.minutes, 0) - r.dep_delay_pos_min) > 0.01

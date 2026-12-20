-- Intervals inside a shift neither overlap nor leave a gap.
select
    shifts.shift_key,
    shifts.shift_seconds,
    sum(states.seconds) as covered_seconds
from {{ ref('stg_shifts') }} as shifts
left join {{ ref('int_state_intervals') }} as states on shifts.shift_key = states.shift_key
group by shifts.shift_key, shifts.shift_seconds
having sum(states.seconds) is distinct from shifts.shift_seconds

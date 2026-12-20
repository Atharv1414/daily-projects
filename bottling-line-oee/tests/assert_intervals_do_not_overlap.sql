select *
from (
    select
        *,
        lag(end_utc) over (partition by line_id order by start_utc) as previous_end_utc
    from {{ ref('int_state_intervals') }}
)
where start_utc < previous_end_utc

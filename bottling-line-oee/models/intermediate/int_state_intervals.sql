-- Turns change-of-state events into intervals with a start, an end and a reason, inside one shift.
-- An event lasts until the next one. Clipping to the shift does three jobs: it splits a stop that
-- crosses a handover, it ends the last stop when the OFF message was lost, and it drops idle time
-- between shifts. Neighbouring rows with the same state are then joined (gaps and islands).
with spans as (
    select
        line_id,
        state_code,
        event_utc as start_utc,
        lead(event_utc, 1, timestamp '9999-01-01')
            over (partition by line_id order by event_utc)
            as end_utc
    from {{ ref('stg_machine_events') }}
),

clipped as (
    select
        shifts.shift_key,
        spans.line_id,
        spans.state_code,
        greatest(spans.start_utc, shifts.start_utc) as start_utc,
        least(spans.end_utc, shifts.end_utc) as end_utc
    from spans
    inner join {{ ref('stg_shifts') }} as shifts
        on
            spans.line_id = shifts.line_id
            and spans.start_utc < shifts.end_utc
            and spans.end_utc > shifts.start_utc
    where spans.state_code <> 'OFF'
),

marked as (
    select
        *,
        count_if(state_code is distinct from previous_state) over (
            partition by shift_key order by start_utc
        ) as island
    from (
        select
            clipped.*,
            lag(clipped.state_code)
                over (partition by clipped.shift_key order by clipped.start_utc)
                as previous_state
        from clipped
    )
)

select
    shift_key,
    line_id,
    state_code,
    min(start_utc) as start_utc,
    max(end_utc) as end_utc,
    date_diff('second', min(start_utc), max(end_utc)) as seconds
from marked
group by shift_key, line_id, state_code, island

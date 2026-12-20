-- Every logged stop, joined up again where a shift change cut it in two, so that counts, MTBF and
-- MTTR are about stops and not about rows.
with stops as (
    select
        states.*,
        lag(states.end_utc) over by_line = states.start_utc
        and lag(states.state_code) over by_line = states.state_code as continues_previous
    from {{ ref('int_state_intervals') }} as states
    where states.state_code <> 'RUN'
    window by_line as (partition by states.line_id order by states.start_utc)
),

numbered as (
    select
        *,
        count_if(continues_previous is not true)
            over (partition by line_id order by start_utc)
            as stop_no
    from stops
)

select
    numbered.line_id,
    numbered.stop_no,
    reasons.reason_code,
    reasons.reason_name,
    reasons.loss_category,
    reasons.is_planned,
    arg_min(numbered.shift_key, numbered.start_utc) as shift_key,
    min(numbered.start_utc) as start_utc,
    max(numbered.end_utc) as end_utc,
    sum(numbered.seconds) as seconds
from numbered
inner join {{ ref('stop_reasons') }} as reasons on numbered.state_code = reasons.reason_code
group by
    numbered.line_id, numbered.stop_no,
    reasons.reason_code, reasons.reason_name, reasons.loss_category, reasons.is_planned

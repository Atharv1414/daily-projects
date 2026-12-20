-- For every counter reading: how long the line was logged as running in the minutes it covers, and
-- how many seconds that output would have taken at the ideal rate. The gap between the two is lost
-- to micro-stops or to slow running.
with readings as (
    select
        output.line_id,
        output.read_utc,
        output.read_utc - to_minutes(output.minutes_covered) as from_utc,
        output.units,
        output.rejects,
        shifts.shift_key,
        shifts.starts_order,
        shifts.start_utc as shift_start_utc,
        shifts.ideal_units_per_second,
        output.units / shifts.ideal_units_per_second as output_seconds
    from {{ ref('int_minute_output') }} as output
    inner join {{ ref('int_shift_orders') }} as shifts
        on
            output.line_id = shifts.line_id
            and output.read_utc > shifts.start_utc
            and output.read_utc <= shifts.end_utc
),

running as (
    select
        readings.line_id,
        readings.read_utc,
        sum(date_diff(
            'second',
            greatest(readings.from_utc, states.start_utc),
            least(readings.read_utc, states.end_utc)
        )) as run_seconds
    from readings
    inner join {{ ref('int_state_intervals') }} as states
        on
            readings.line_id = states.line_id
            and readings.shift_key = states.shift_key
            and readings.from_utc < states.end_utc
            and readings.read_utc > states.start_utc
    where states.state_code = 'RUN'
    group by readings.line_id, readings.read_utc
),

changeovers as (
    select
        shift_key,
        max(end_utc) as changeover_end_utc
    from {{ ref('int_state_intervals') }}
    where state_code = 'CHANGEOVER'
    group by shift_key
)

select
    readings.shift_key,
    readings.line_id,
    readings.read_utc,
    readings.units,
    readings.rejects,
    readings.output_seconds,
    readings.rejects / readings.ideal_units_per_second as reject_seconds,
    coalesce(running.run_seconds, 0) as run_seconds,
    run_seconds >= 30
    and readings.output_seconds < {{ var('micro_stop_threshold') }} * run_seconds as is_micro_stop,
    readings.read_utc
    <= changeovers.changeover_end_utc + interval {{ var('startup_minutes') }} minute as is_startup
from readings
left join running
    on
        readings.line_id = running.line_id
        and readings.read_utc = running.read_utc
left join changeovers on readings.shift_key = changeovers.shift_key

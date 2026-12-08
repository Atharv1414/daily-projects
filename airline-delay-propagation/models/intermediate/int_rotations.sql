-- Each aircraft's day in order, with every departure delay split into
--   reactionary: waiting for the aircraft (it arrived late and needed its minimum turn), and
--   primary: new delay that started on this sector.
-- reactionary = min(departure delay, max(0, inbound arrival + minimum turn - scheduled out)).
with operated as (
    select *
    from {{ ref('int_flights') }}
    where not is_cancelled and actual_out_utc is not null
),

sequenced as (
    select
        *,
        row_number() over (partition by tail, flight_date order by sched_out_utc) as sector_seq,
        lag(flight_id) over w as prev_flight_id,
        lag(sched_in_utc) over w as prev_sched_in_utc,
        lag(actual_in_utc) over w as prev_actual_in_utc,
        lag(arr_delay_min) over w as prev_arr_delay_min,
        lag(time_quality) over w as prev_time_quality
    from operated
    window w as (partition by tail, flight_date order by sched_out_utc)
),

decomposed as (
    select
        *,
        greatest(dep_delay_min, 0) as dep_delay_pos_min,
        {{ minutes_between('prev_sched_in_utc', 'sched_out_utc') }} as sched_turn_min,
        {{ minutes_between('prev_actual_in_utc', 'actual_out_utc') }} as actual_turn_min,
        case
            when prev_flight_id is null then 0.0
            when prev_actual_in_utc is null then null
            else least(
                greatest(dep_delay_min, 0),
                greatest(
                    0,
                    {{ minutes_between('sched_out_utc', 'prev_actual_in_utc') }} + min_turn_minutes
                )
            )
        end as reactionary_min
    from sequenced
)

select
    *,
    sched_turn_min - min_turn_minutes as turn_buffer_min,
    dep_delay_pos_min - reactionary_min as primary_min,
    case
        when prev_flight_id is null then 'first sector'
        when prev_actual_in_utc is null then 'inbound times unusable'
        else 'decomposed'
    end as decomposition_status
from decomposed

-- Schedule + actual times + passengers: one row per scheduled sector.
select
    s.flight_id,
    s.flight_date,
    s.flight_no,
    s.rotation_id,
    s.base,
    s.route,
    s.origin,
    s.destination,
    coalesce(t.tail, s.planned_tail) as tail,
    s.aircraft_type,
    a.seats,
    a.min_turn_minutes,
    s.distance_km,
    s.sched_dep_local,
    cast(split_part(s.sched_dep_local, ':', 1) as integer) as sched_dep_hour_local,
    s.sched_out_utc,
    s.sched_in_utc,
    s.is_cancelled,
    s.cancel_reason,
    s.cancel_notice_hours,
    t.actual_out_utc,
    t.actual_off_utc,
    t.actual_on_utc,
    case when t.time_quality <> 'invalid sequence' then t.actual_in_utc end as actual_in_utc,
    coalesce(t.time_quality, case when s.is_cancelled then 'cancelled' else 'no messages' end)
        as time_quality,
    coalesce(t.had_correction, false) as had_correction,
    {{ minutes_between('s.sched_out_utc', 't.actual_out_utc') }} as dep_delay_min,
    case
        when t.time_quality <> 'invalid sequence'
            then {{ minutes_between('s.sched_in_utc', 't.actual_in_utc') }}
    end as arr_delay_min,
    {{ minutes_between('t.actual_out_utc', 't.actual_off_utc') }} as taxi_out_min,
    case
        when t.time_quality <> 'invalid sequence'
            then {{ minutes_between('t.actual_out_utc', 't.actual_in_utc') }}
    end as actual_block_min,
    {{ minutes_between('s.sched_out_utc', 's.sched_in_utc') }} as sched_block_min,
    b.pax_booked
from {{ ref('stg_flight_schedule') }} as s
left join {{ ref('int_flight_times') }} as t on s.flight_id = t.flight_id
left join {{ ref('stg_aircraft') }} as a on coalesce(t.tail, s.planned_tail) = a.tail
left join {{ ref('stg_bookings') }} as b on s.flight_id = b.flight_id

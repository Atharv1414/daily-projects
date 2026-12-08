{{
    config(
        materialized='incremental',
        unique_key='flight_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}
-- One row per scheduled sector. Incremental: each run re-processes the last few days
-- (incremental_lookback_days) so late ACARS corrections and delay codes are picked up.
with dominant_root as (
    select
        flight_id,
        arg_max(root_cause, minutes) as dominant_root_cause,
        sum(minutes) filter (where hops = 0) as own_minutes,
        sum(minutes) filter (where hops > 0) as inherited_minutes
    from {{ ref('int_delay_attribution') }}
    group by flight_id
)

select
    f.flight_id,
    f.flight_date,
    f.flight_no,
    f.route,
    f.origin,
    f.destination,
    f.tail,
    d.aircraft_key,
    f.aircraft_type,
    f.seats,
    f.pax_booked,
    f.distance_km,
    f.base,
    f.rotation_id,
    f.sched_dep_local,
    f.sched_dep_hour_local,
    f.sched_out_utc,
    f.sched_in_utc,
    f.actual_out_utc,
    f.actual_in_utc,
    f.is_cancelled,
    f.cancel_reason,
    f.cancel_notice_hours,
    f.time_quality,
    f.had_correction,
    f.dep_delay_min,
    f.arr_delay_min,
    f.sched_block_min,
    f.actual_block_min,
    f.taxi_out_min,
    r.sector_seq,
    r.sector_seq = 1 as is_first_sector,
    r.sched_turn_min,
    r.turn_buffer_min,
    r.reactionary_min,
    r.primary_min,
    r.decomposition_status,
    coalesce(c.primary_cause, case when r.primary_min > 0 then 'uncoded' end)
        as coded_primary_cause,
    coalesce(c.primary_is_extraordinary, false) as coded_extraordinary,
    dr.dominant_root_cause,
    w.visibility_band,
    w.wind_band,
    w.gust_kt,
    f.dep_delay_min <= {{ var('otp_threshold_minutes') }} as is_on_time_departure,
    f.arr_delay_min <= {{ var('otp_threshold_minutes') }} as is_on_time_arrival,
    f.arr_delay_min >= 180 as is_three_hours_late
from {{ ref('int_flights') }} as f
left join {{ ref('int_rotations') }} as r on f.flight_id = r.flight_id
left join {{ ref('int_coded_delays') }} as c on f.flight_id = c.flight_id
left join dominant_root as dr on f.flight_id = dr.flight_id
left join {{ ref('int_weather_at_departure') }} as w on f.flight_id = w.flight_id
left join {{ ref('dim_aircraft') }} as d
    on f.tail = d.tail and f.flight_date between d.valid_from and d.valid_to
{% if is_incremental() %}
    where f.flight_date >= (
        select max(prev_run.flight_date) - {{ var('incremental_lookback_days') }}
        from {{ this }} as prev_run
    )
{% endif %}

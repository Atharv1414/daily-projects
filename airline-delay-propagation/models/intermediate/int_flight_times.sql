-- One row per operated flight with its four ACARS times and a data-quality verdict.
with pivoted as (
    select
        flight_id,
        any_value(tail) as tail,
        max(event_time_utc) filter (where event_type = 'OUT') as actual_out_utc,
        max(event_time_utc) filter (where event_type = 'OFF') as actual_off_utc,
        max(event_time_utc) filter (where event_type = 'ON') as actual_on_utc,
        max(event_time_utc) filter (where event_type = 'IN') as actual_in_utc,
        bool_or(was_corrected) as had_correction,
        sum(messages_received) - count(*) as duplicate_messages
    from {{ ref('stg_oooi_events') }}
    group by flight_id
)

select
    *,
    case
        when actual_out_utc is null or actual_in_utc is null then 'missing block times'
        when
            actual_in_utc < actual_out_utc
            or actual_in_utc < actual_on_utc
            or actual_on_utc < actual_off_utc
            or actual_off_utc < actual_out_utc then 'invalid sequence'
        when actual_off_utc is null or actual_on_utc is null then 'missing airborne times'
        else 'complete'
    end as time_quality
from pivoted

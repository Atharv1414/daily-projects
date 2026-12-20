{{ config(
    materialized='incremental',
    unique_key=['line_id', 'read_utc'],
    incremental_strategy='delete+insert'
) }}

-- Units made since the previous reading, from counters that wrap round and restart.
-- A lower reading means one of two things. If wrapping round would mean an output that the line can
-- reach, the counter wrapped and the missing part is added back. If it would mean an impossible
-- output, the PLC restarted, and the new reading is all there is.
-- On an incremental run the last few days are worked through again, because readings can be late;
-- one extra day is read so that the first recomputed reading still has the one before it.
with readings as (
    select *
    from {{ ref('stg_counter_readings') }}
    {% if is_incremental() %}
        where read_utc > (
            select max(loaded.read_utc) - interval {{ var('incremental_lookback_days') + 1 }} day
            from {{ this }} as loaded
        )
    {% endif %}
),

paired as (
    select
        line_id,
        read_utc,
        unit_counter,
        reject_counter,
        lag(read_utc) over by_line as previous_read_utc,
        lag(unit_counter) over by_line as previous_units,
        lag(reject_counter) over by_line as previous_rejects
    from readings
    window by_line as (partition by line_id order by read_utc)
),

measured as (
    select
        *,
        unit_counter - previous_units + {{ var('counter_modulus') }} as units_if_wrapped,
        reject_counter - previous_rejects + {{ var('counter_modulus') }} as rejects_if_wrapped,
        {{ var('max_units_per_minute') }}
        * date_diff('minute', previous_read_utc, read_utc) as most_possible,
        case
            when previous_units is null then 'first'
            when unit_counter >= previous_units and reject_counter >= previous_rejects then 'normal'
            when unit_counter < previous_units and units_if_wrapped <= most_possible then 'wrapped'
            when
                unit_counter >= previous_units and rejects_if_wrapped <= most_possible
                then 'rejects wrapped'
            else 'restarted'
        end as counter_event
    from paired
)

select
    line_id,
    read_utc,
    least(coalesce(date_diff('minute', previous_read_utc, read_utc), 1), 60) as minutes_covered,
    counter_event,
    case counter_event
        when 'first' then 0
        when 'wrapped' then units_if_wrapped
        when 'restarted' then unit_counter
        else unit_counter - previous_units
    end as units,
    case counter_event
        when 'first' then 0
        when 'rejects wrapped' then rejects_if_wrapped
        when 'restarted' then reject_counter
        else reject_counter - previous_rejects
    end as rejects
from measured
{% if is_incremental() %}
    where read_utc > (
        select max(loaded.read_utc) - interval {{ var('incremental_lookback_days') }} day
        from {{ this }} as loaded
    )
{% endif %}

-- ACARS out/off/on/in messages, one per event, as received from the aircraft. Realistic faults:
--   * ~3% of messages are delivered twice;
--   * the two Manchester Dash 8s had their units on UK local time during BST: ~40% of their
--     summer messages arrive an hour late-stamped, and a corrected message follows next day;
--   * ~2% of flights never send OFF and ON (data link outage);
--   * ~0.2% of flights send an IN time before the ON time, never corrected.
with flights as (
    select
        *,
        {{ unit_random('flight_id', 'oooi_fault') }} as fault_draw
    from {{ ref('gen_flight_actuals') }}
    where cancel_reason is null
),

events as (
    select
        f.flight_id,
        f.tail,
        f.flight_date,
        f.fault_draw,
        e.event_type,
        e.event_order,
        case e.event_type
            when 'OUT' then f.actual_out_utc
            when 'OFF' then f.actual_off_utc
            when 'ON' then f.actual_on_utc
            else
                case
                    when f.fault_draw < 0.002 then f.actual_on_utc - interval 7 minute else
                        f.actual_in_utc
                end
        end as event_time_utc
    from flights as f
    cross join (
        values ('OUT', 1), ('OFF', 2), ('ON', 3), ('IN', 4)
    ) as e (event_type, event_order)
    where not (f.fault_draw between 0.01 and 0.03 and e.event_type in ('OFF', 'ON'))
),

first_delivery as (
    select
        flight_id,
        tail,
        event_type,
        event_order,
        event_time_utc as true_time_utc,
        case
            when
                tail in ('G-CLQE', 'G-CLQF')
                and {{ is_bst('flight_date') }}
                and {{ unit_random("flight_id || event_type", 'bst_bug') }} < 0.4
                then event_time_utc + interval 1 hour
            else event_time_utc
        end as event_time_utc,
        event_time_utc + to_seconds(
            cast(30 + 240 * {{ unit_random("flight_id || event_type", 'latency') }} as bigint)
        ) as received_at
    from events
),

all_messages as (
    select
        flight_id,
        tail,
        event_type,
        event_order,
        event_time_utc,
        received_at
    from first_delivery
    union all
    -- duplicates
    select
        flight_id,
        tail,
        event_type,
        event_order,
        event_time_utc,
        received_at + interval 2 minute as received_at
    from first_delivery
    where {{ unit_random("flight_id || event_type", 'dup') }} < 0.03
    union all
    -- next-day corrections for the local-time units
    select
        flight_id,
        tail,
        event_type,
        event_order,
        true_time_utc as event_time_utc,
        received_at + interval 1 day as received_at
    from first_delivery
    where event_time_utc <> true_time_utc
)

select
    row_number() over (order by received_at, flight_id, event_order) as message_id,
    flight_id,
    tail,
    event_type,
    event_time_utc,
    received_at
from all_messages

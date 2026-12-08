-- One row per flight and event type: the latest message received wins, which removes
-- duplicates and applies next-day corrections.
select
    flight_id,
    tail,
    event_type,
    event_time_utc,
    received_at,
    count(*) over (partition by flight_id, event_type) as messages_received,
    count(distinct event_time_utc) over (partition by flight_id, event_type) > 1 as was_corrected
from {{ ref('raw_oooi_events') }}
qualify
    row_number() over (
        partition by flight_id, event_type order by received_at desc, message_id desc
    ) = 1

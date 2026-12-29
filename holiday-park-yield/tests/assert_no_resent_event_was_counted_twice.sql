-- The feed re-sends about one event in fifty. Every one of them has to have been collapsed.
select
    event_id,
    count(*) as rows_kept
from {{ ref('stg_booking_events') }}
group by event_id
having count(*) > 1

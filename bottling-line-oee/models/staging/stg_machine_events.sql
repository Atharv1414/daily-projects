-- The latest version of each event that had arrived, once.
select
    event_id,
    line_id,
    event_utc,
    state_code,
    version > 1 as was_recoded
from {{ ref('raw_machine_events') }}
where received_utc <= timestamp '{{ var("loaded_until") }}'
qualify row_number() over (partition by event_id order by version desc, received_utc asc) = 1

select
    line_id,
    read_utc,
    unit_counter,
    reject_counter,
    received_utc
from {{ ref('raw_counter_readings') }}
where received_utc <= timestamp '{{ var("loaded_until") }}'
qualify row_number() over (partition by line_id, read_utc order by received_utc) = 1

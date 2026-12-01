select
    event_id,
    xg
from {{ ref('int_shots') }}
where is_penalty and xg <> 0.76

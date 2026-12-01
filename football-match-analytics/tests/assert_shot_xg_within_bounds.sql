select
    event_id,
    xg
from {{ ref('int_shots') }}
where xg <= 0 or xg >= 1

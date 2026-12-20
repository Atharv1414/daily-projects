-- Line 1 drifts low from 20 to 22 October. The chart must call it the longest episode of all.
select *
from (
    select *
    from {{ ref('mart_fill_episodes') }}
    qualify row_number() over (order by signals desc) = 1
)
where
    line_id <> 1
    or shift_ml >= 0
    or last_signal_utc not between timestamp '2026-10-20' and timestamp '2026-10-24'

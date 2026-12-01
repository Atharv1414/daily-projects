-- Minutes are measured on a 90-minute basis (stoppage time ignored), the usual convention for
-- per-90 statistics.
select
    match_id,
    club_id,
    player_id,
    slot_no,
    is_starter,
    minute_on,
    minute_off,
    least(coalesce(minute_off, 90), 90) - least(minute_on, 90) as minutes_played
from {{ ref('raw_lineups') }}

-- At kick-off and at minute 89 every side has exactly eleven players on the pitch.
with checkpoints as (
    select 0 as check_minute
    union all
    select 89 as check_minute
)

select
    lineups.match_id,
    lineups.club_id,
    checkpoints.check_minute,
    count(*) as players_on_pitch
from {{ ref('stg_lineups') }} as lineups
inner join checkpoints
    on
        lineups.minute_on <= checkpoints.check_minute
        and checkpoints.check_minute < coalesce(lineups.minute_off, 1000)
group by lineups.match_id, lineups.club_id, checkpoints.check_minute
having count(*) <> 11

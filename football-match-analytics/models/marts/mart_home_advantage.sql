-- Home advantage cut several ways in one pass with CUBE (shorthand for the grouping sets
-- (venue, slot), (venue), (slot) and ()). grouping() tells subtotal rows apart from nulls.
with matches as (
    select * from {{ ref('fct_team_matches') }}
)

select
    case
        when grouping(is_home) = 1 then 'all'
        when is_home then 'home'
        else 'away'
    end as venue,
    case when grouping(kickoff_slot) = 1 then 'all' else kickoff_slot end as kickoff_slot,
    count(*) as team_matches,
    round(avg(points), 3) as points_per_game,
    round(avg(goals_for), 3) as goals_per_game,
    round(avg(xg_for), 3) as xg_per_game,
    round(avg(shots), 2) as shots_per_game,
    round(avg(cast(result = 'W' as double)), 3) as win_rate
from matches
group by cube(is_home, kickoff_slot)
order by venue, kickoff_slot

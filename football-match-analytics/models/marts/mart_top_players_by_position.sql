-- Top three qualified players in each position by the stat that matters most for the role.
with players as (
    select
        *,
        case
            when position_name in ('Forward', 'Midfielder') then np_xg_per90
            else ball_wins_per90
        end as key_metric,
        case
            when position_name in ('Forward', 'Midfielder') then 'np_xg_per90'
            else 'ball_wins_per90'
        end as key_metric_name
    from {{ ref('mart_player_season') }}
    where is_qualified and position_name <> 'Goalkeeper'
)

select
    position_name,
    row_number() over (partition by position_name order by key_metric desc, player_id asc)
        as position_rank,
    player_name,
    club_name,
    minutes_played,
    key_metric_name,
    key_metric,
    goals,
    np_xg
from players
qualify position_rank <= 3
order by position_name, position_rank

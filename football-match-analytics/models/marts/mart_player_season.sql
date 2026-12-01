-- Player season totals and per-90 rates, with percentile ranks within position for players who
-- reached the minutes threshold.
with minutes as (
    select
        player_id,
        count(*) as appearances,
        count_if(is_starter) as games_started,
        sum(minutes_played) as minutes_played
    from {{ ref('stg_lineups') }}
    group by player_id
),

actions as (
    select
        player_id,
        count_if(event_type = 'shot') as shots,
        count_if(is_goal) as goals,
        coalesce(sum(xg), 0) as xg,
        coalesce(sum(case when is_penalty then 0 else xg end), 0) as np_xg,
        count_if(event_type = 'pass') as passes,
        count_if(event_type = 'pass' and outcome = 'complete') as passes_completed,
        count_if(event_type in ('tackle', 'interception')) as ball_wins
    from {{ ref('fct_match_events') }}
    group by player_id
),

combined as (
    select
        players.player_id,
        players.player_name,
        players.club_name,
        players.position_name,
        minutes.appearances,
        minutes.games_started,
        minutes.minutes_played,
        coalesce(actions.shots, 0) as shots,
        coalesce(actions.goals, 0) as goals,
        round(coalesce(actions.xg, 0), 2) as xg,
        round(coalesce(actions.np_xg, 0), 2) as np_xg,
        coalesce(actions.passes, 0) as passes,
        round(actions.passes_completed / nullif(actions.passes, 0), 3) as pass_completion,
        coalesce(actions.ball_wins, 0) as ball_wins,
        minutes.minutes_played >= {{ var('min_minutes_per90') }} as is_qualified
    from {{ ref('dim_player') }} as players
    inner join minutes on players.player_id = minutes.player_id
    left join actions on players.player_id = actions.player_id
)

select
    *,
    round(goals * 90.0 / nullif(minutes_played, 0), 3) as goals_per90,
    round(np_xg * 90.0 / nullif(minutes_played, 0), 3) as np_xg_per90,
    round(ball_wins * 90.0 / nullif(minutes_played, 0), 2) as ball_wins_per90,
    case
        when is_qualified
            then round(percent_rank() over (
                partition by position_name, is_qualified
                order by np_xg * 90.0 / nullif(minutes_played, 0)
            ), 3)
    end as np_xg_per90_percentile
from combined

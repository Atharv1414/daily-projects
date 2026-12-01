-- Match scores must equal the goal events in the cleaned feed.
with goal_events as (
    select
        match_id,
        club_id,
        count(*) as goals
    from {{ ref('fct_match_events') }}
    where is_goal
    group by match_id, club_id
)

select matches.match_id
from {{ ref('fct_matches') }} as matches
left join goal_events as home_goals
    on matches.match_id = home_goals.match_id and matches.home_club_id = home_goals.club_id
left join goal_events as away_goals
    on matches.match_id = away_goals.match_id and matches.away_club_id = away_goals.club_id
where
    matches.home_goals <> coalesce(home_goals.goals, 0)
    or matches.away_goals <> coalesce(away_goals.goals, 0)

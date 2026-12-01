-- One row per match with both sides' goals, xG and expected points.
with team_matches as (
    select * from {{ ref('fct_team_matches') }}
),

fixtures as (
    select * from {{ ref('stg_fixtures') }}
)

select
    fixtures.match_id,
    fixtures.round_no,
    fixtures.played_date,
    fixtures.kickoff_at,
    fixtures.kickoff_slot,
    fixtures.was_postponed,
    fixtures.attendance,
    fixtures.home_club_id,
    fixtures.away_club_id,
    home.goals_for as home_goals,
    away.goals_for as away_goals,
    {{ result_code('home.goals_for', 'away.goals_for') }} as home_result,
    round(home.xg_for, 2) as home_xg,
    round(away.xg_for, 2) as away_xg,
    home.shots as home_shots,
    away.shots as away_shots,
    home.possession_share as home_possession_share,
    home.expected_points as home_expected_points,
    away.expected_points as away_expected_points
from fixtures
inner join team_matches as home
    on fixtures.match_id = home.match_id and home.is_home
inner join team_matches as away
    on fixtures.match_id = away.match_id and not away.is_home

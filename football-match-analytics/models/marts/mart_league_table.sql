-- Final league table with the official tie-breakers (points, goal difference, goals scored),
-- alongside an expected-points table built from chance quality.
with team_matches as (
    select * from {{ ref('fct_team_matches') }}
),

totals as (
    select
        club_id,
        count(*) as played,
        count_if(result = 'W') as won,
        count_if(result = 'D') as drawn,
        count_if(result = 'L') as lost,
        sum(goals_for) as goals_for,
        sum(goals_against) as goals_against,
        sum(goals_for) - sum(goals_against) as goal_difference,
        sum(points) as points,
        round(sum(xg_for), 1) as xg_for,
        round(sum(xg_against), 1) as xg_against,
        round(sum(xg_for) - sum(xg_against), 1) as xg_difference,
        round(sum(expected_points), 1) as expected_points
    from team_matches
    group by club_id
)

select
    rank() over (
        order by totals.points desc, totals.goal_difference desc, totals.goals_for desc
    ) as league_position,
    clubs.club_name,
    totals.*,
    round(totals.points - totals.expected_points, 1) as points_above_expected,
    rank() over (order by totals.expected_points desc) as expected_position
from totals
inner join {{ ref('dim_club') }} as clubs on totals.club_id = clubs.club_id
order by league_position

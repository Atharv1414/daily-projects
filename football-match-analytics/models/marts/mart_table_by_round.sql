-- League position after every round: running totals over a club x round grid, ranked per round.
-- Postponed fixtures count in the round they were scheduled for.
with rounds as (
    select distinct round_no
    from {{ ref('fct_team_matches') }}
),

grid as (
    select
        clubs.club_id,
        rounds.round_no
    from {{ ref('dim_club') }} as clubs
    cross join rounds
),

per_round as (
    select
        grid.club_id,
        grid.round_no,
        coalesce(matches.points, 0) as points,
        coalesce(matches.goals_for - matches.goals_against, 0) as goal_difference,
        coalesce(matches.goals_for, 0) as goals_for
    from grid
    left join {{ ref('fct_team_matches') }} as matches
        on grid.club_id = matches.club_id and grid.round_no = matches.round_no
),

running as (
    select
        club_id,
        round_no,
        sum(points) over club_rounds as points,
        sum(goal_difference) over club_rounds as goal_difference,
        sum(goals_for) over club_rounds as goals_for
    from per_round
    window club_rounds as (
        partition by club_id order by round_no rows between unbounded preceding and current row
    )
)

select
    running.*,
    rank() over (
        partition by running.round_no
        order by running.points desc, running.goal_difference desc, running.goals_for desc
    ) as league_position
from running

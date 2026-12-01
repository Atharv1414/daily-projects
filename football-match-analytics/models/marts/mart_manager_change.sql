-- The "new manager bounce": results and chance quality in the matches either side of a change.
--
-- Matches are attached to the manager in charge with a range join onto the type 2 dimension.
-- If points improve but xG difference does not, the bounce is more likely regression to the
-- mean (the old manager was sacked after an unlucky run) than better football.
{% set window_matches = 8 %}

with spells as (
    select * from {{ ref('dim_manager') }}
),

matches as (
    select
        team_matches.*,
        spells.manager_spell_id,
        spells.manager_name,
        spells.valid_from
    from {{ ref('fct_team_matches') }} as team_matches
    inner join spells
        on
            team_matches.club_id = spells.club_id
            and team_matches.played_date >= spells.valid_from
            and team_matches.played_date <= coalesce(spells.valid_to, date '9999-12-31')
),

changes as (
    select
        club_id,
        valid_from as change_date,
        manager_name as new_manager
    from spells
    where valid_from > date '{{ var("season_start") }}'
),

around_change as (
    select
        changes.club_id,
        changes.change_date,
        changes.new_manager,
        case
            when matches.played_date < changes.change_date then 'before' else 'after'
        end as phase,
        matches.points,
        matches.expected_points,
        matches.goals_for - matches.goals_against as goal_difference,
        matches.xg_for - matches.xg_against as xg_difference,
        row_number() over (
            partition by
                changes.club_id,
                matches.played_date < changes.change_date
            order by abs(date_diff('day', changes.change_date, matches.played_date))
        ) as distance_rank
    from changes
    inner join matches on changes.club_id = matches.club_id
)

select
    around_change.club_id,
    clubs.club_name,
    around_change.new_manager,
    around_change.change_date,
    around_change.phase,
    count(*) as matches,
    round(avg(around_change.points), 2) as points_per_game,
    round(avg(around_change.expected_points), 2) as expected_points_per_game,
    round(avg(around_change.goal_difference), 2) as goal_difference_per_game,
    round(avg(around_change.xg_difference), 2) as xg_difference_per_game
from around_change
inner join {{ ref('dim_club') }} as clubs on around_change.club_id = clubs.club_id
where around_change.distance_rank <= {{ window_matches }}
group by
    around_change.club_id,
    clubs.club_name,
    around_change.new_manager,
    around_change.change_date,
    around_change.phase
order by around_change.change_date asc, around_change.phase desc

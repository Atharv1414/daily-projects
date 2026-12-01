-- Simulation internals (not part of the "feed"): one row per possession. Club ratings from the
-- seed decide who has the ball, how long they keep it, how often a possession ends in a shot and
-- how well shots are finished. Staging models never read this table; they only see the event
-- feed derived from it, as an analyst would.
with fixtures as (
    select
        match_id,
        home_club_id,
        away_club_id
    from {{ ref('raw_fixtures') }}
),

match_setup as (
    select
        fixtures.match_id,
        fixtures.home_club_id,
        fixtures.away_club_id,
        home.control / (home.control + away.control) + 0.03 as home_control,
        175 + {{ rand_int("fixtures.match_id, 'possessions'", 30) }} as n_possessions
    from fixtures
    inner join {{ ref('clubs') }} as home on fixtures.home_club_id = home.club_id
    inner join {{ ref('clubs') }} as away on fixtures.away_club_id = away.club_id
),

possessions as (
    select
        match_id,
        home_club_id,
        away_club_id,
        home_control,
        n_possessions,
        cast(unnest(range(n_possessions)) as integer) + 1 as possession_no
    from match_setup
),

with_team as (
    select
        possessions.match_id,
        possessions.possession_no,
        possessions.n_possessions,
        case when possessions.possession_no <= possessions.n_possessions / 2 then 1 else 2 end
            as period,
        {{ uniform("possessions.match_id, possessions.possession_no, 'team'") }}
        < possessions.home_control as is_home,
        possessions.home_club_id,
        possessions.away_club_id
    from possessions
),

rated as (
    select
        with_team.match_id,
        with_team.possession_no,
        with_team.period,
        with_team.is_home,
        team.club_id,
        opponent.club_id as opponent_club_id,
        team.attack,
        team.control,
        team.finishing,
        team.press,
        opponent.defence as opponent_defence,
        opponent.press as opponent_press
    from with_team
    inner join {{ ref('clubs') }} as team
        on team.club_id = case
            when with_team.is_home then with_team.home_club_id else with_team.away_club_id
        end
    inner join {{ ref('clubs') }} as opponent
        on opponent.club_id = case
            when with_team.is_home then with_team.away_club_id else with_team.home_club_id
        end
),

shaped as (
    select
        *,
        cast(least(
            18,
            1 + floor(
                -ln(1.0 - {{ uniform("match_id, possession_no, 'length'") }}) * 3.2 * control
            )
        ) as integer) as n_events,
        12.0
        + 40.0 * {{ uniform("match_id, possession_no, 'startx'") }}
        + 25.0 * press * {{ uniform("match_id, possession_no, 'press'") }} as start_x
    from rated
),

ended as (
    select
        *,
        0.13
        * attack
        * opponent_defence
        * (0.75 + 0.05 * least(n_events, 8))
        * case when is_home then 1.06 else 1.0 end as shot_probability,
        {{ uniform("match_id, possession_no, 'end'") }} as u_end,
        {{ uniform("match_id, possession_no, 'end2'") }} as u_end_type
    from shaped
),

typed as (
    select
        *,
        case
            when u_end < shot_probability then 'shot'
            when u_end_type < 0.55 then 'turnover'
            when u_end_type < 0.82 then 'out_of_play'
            when u_end_type < 0.94 then 'foul'
            else 'offside'
        end as end_type,
        n_events * (2.5 + 3.0 * {{ uniform("match_id, possession_no, 'pace'") }})
        + 8.0 + 20.0 * {{ uniform("match_id, possession_no, 'dead'") }} as duration_s
    from ended
),

shots as (
    select
        *,
        end_type = 'shot' and {{ uniform("match_id, possession_no, 'pen'") }} < 0.022
            as is_penalty,
        case
            when {{ uniform("match_id, possession_no, 'long'") }} < 0.42
                then 62.0 + 17.0 * {{ uniform("match_id, possession_no, 'sx'") }}
            else 79.0 + 18.0 * {{ uniform("match_id, possession_no, 'sx'") }}
        end as raw_shot_x,
        ({{ uniform("match_id, possession_no, 'sy'") }} - 0.5) as raw_shot_y_offset,
        {{ uniform("match_id, possession_no, 'header'") }} as u_header,
        {{ uniform("match_id, possession_no, 'pressure'") }} < 0.20 + 0.45 * opponent_press
            as under_pressure
    from typed
),

located as (
    select
        *,
        case when is_penalty then 89.5 else raw_shot_x end as shot_x,
        case
            when is_penalty then 50.0
            else 50.0 + raw_shot_y_offset * (20.0 + (100.0 - raw_shot_x) * 1.2)
        end as shot_y,
        not is_penalty and raw_shot_x > 86.0 and u_header < 0.35 as is_header
    from shots
),

finished as (
    select
        *,
        least(
            0.97,
            {{ xg("shot_x", "shot_y", "is_header", "under_pressure", "is_penalty") }} * finishing
        ) as true_goal_probability
    from located
),

timed as (
    select
        *,
        sum(duration_s) over (
            partition by match_id, period
            order by possession_no
            rows between unbounded preceding and 1 preceding
        ) as elapsed_before_s,
        sum(duration_s) over (partition by match_id, period) as period_total_s
    from finished
)

select
    match_id,
    possession_no,
    period,
    club_id,
    opponent_club_id,
    is_home,
    n_events,
    start_x,
    end_type,
    is_penalty,
    is_header,
    under_pressure,
    shot_x,
    shot_y,
    true_goal_probability,
    end_type = 'shot'
    and {{ uniform("match_id, possession_no, 'goal'") }} < true_goal_probability as is_goal,
    -- Scale each half to 47 (first) or 49 (second) minutes including stoppage time.
    (case when period = 1 then 0 else 45 * 60 end)
    + coalesce(elapsed_before_s, 0) / period_total_s
    * (case when period = 1 then 47 else 49 end) * 60 as clock_start_s,
    duration_s / period_total_s * (case when period = 1 then 47 else 49 end) * 60
        as clock_duration_s
from timed

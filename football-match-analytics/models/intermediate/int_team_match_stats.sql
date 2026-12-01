-- One row per club per match with attacking, passing and pressing statistics.
--
-- PPDA (passes allowed per defensive action) measures pressing: the opponent's passes in their
-- own 60% of the pitch divided by our tackles, interceptions and fouls in that same area.
-- Coordinates are in each actor's attacking direction, so "opponent's own 60%" is x < 60 for
-- their passes and x >= 40 for our defensive actions.
with spine as (
    select * from {{ ref('int_team_matches') }}
),

events as (
    select * from {{ ref('stg_match_events') }}
),

shots as (
    select * from {{ ref('int_shots') }}
),

event_stats as (
    select
        match_id,
        club_id,
        count_if(is_on_ball) as on_ball_actions,
        count_if(event_type = 'pass') as passes,
        count_if(event_type = 'pass' and outcome = 'complete') as passes_completed,
        count_if(event_type = 'pass' and x_coord >= 66.7) as final_third_passes,
        count_if(event_type = 'pass' and x_coord < 60) as own_area_passes,
        count_if(is_defensive_action and x_coord >= 40) as high_defensive_actions,
        count_if(is_defensive_action) as defensive_actions
    from events
    group by match_id, club_id
),

shot_stats as (
    select
        match_id,
        club_id,
        count(*) as shots,
        count_if(is_on_target) as shots_on_target,
        count_if(is_goal) as goals,
        sum(xg) as xg,
        sum(case when is_penalty then 0 else xg end) as np_xg,
        count_if(xg >= 0.3) as big_chances
    from shots
    group by match_id, club_id
),

combined as (
    select
        spine.*,
        coalesce(own_shots.goals, 0) as goals_for,
        coalesce(opp_shots.goals, 0) as goals_against,
        coalesce(own_shots.shots, 0) as shots,
        coalesce(own_shots.shots_on_target, 0) as shots_on_target,
        coalesce(own_shots.big_chances, 0) as big_chances,
        coalesce(own_shots.xg, 0) as xg_for,
        coalesce(opp_shots.xg, 0) as xg_against,
        coalesce(own_shots.np_xg, 0) as np_xg_for,
        own_events.passes,
        own_events.passes_completed,
        own_events.on_ball_actions,
        opp_events.on_ball_actions as opponent_on_ball_actions,
        own_events.final_third_passes,
        opp_events.final_third_passes as opponent_final_third_passes,
        opp_events.own_area_passes as opponent_own_area_passes,
        own_events.high_defensive_actions,
        own_events.defensive_actions
    from spine
    left join shot_stats as own_shots
        on spine.match_id = own_shots.match_id and spine.club_id = own_shots.club_id
    left join shot_stats as opp_shots
        on spine.match_id = opp_shots.match_id and spine.opponent_club_id = opp_shots.club_id
    left join event_stats as own_events
        on spine.match_id = own_events.match_id and spine.club_id = own_events.club_id
    left join event_stats as opp_events
        on
            spine.match_id = opp_events.match_id
            and spine.opponent_club_id = opp_events.club_id
)

select
    *,
    {{ match_points('goals_for', 'goals_against') }} as points,
    {{ result_code('goals_for', 'goals_against') }} as result,
    round(passes_completed / nullif(passes, 0), 4) as pass_completion,
    round(on_ball_actions / nullif(on_ball_actions + opponent_on_ball_actions, 0), 4)
        as possession_share,
    round(
        final_third_passes / nullif(final_third_passes + opponent_final_third_passes, 0), 4
    ) as field_tilt,
    round(opponent_own_area_passes / nullif(high_defensive_actions, 0), 2) as ppda
from combined

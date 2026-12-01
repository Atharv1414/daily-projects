-- Every shot with its geometry and expected-goals value from the logistic xG model.
with shots as (
    select *
    from {{ ref('stg_match_events') }}
    where event_type = 'shot'
)

select
    event_id,
    match_id,
    period,
    match_minute,
    club_id,
    player_id,
    outcome,
    is_goal,
    is_header,
    is_penalty,
    under_pressure,
    x_coord,
    y_coord,
    round({{ shot_distance_m('x_coord', 'y_coord') }}, 2) as distance_m,
    round(degrees({{ shot_angle_rad('x_coord', 'y_coord') }}), 1) as angle_deg,
    {{ xg('x_coord', 'y_coord', 'is_header', 'under_pressure', 'is_penalty') }} as xg,
    outcome in ('goal', 'saved') as is_on_target
from shots

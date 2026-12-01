-- Pre-match forecasts from Elo ratings, looked up with an ASOF join: for each team-match, the
-- latest rating recorded strictly before kick-off. Forecasts are scored with the Brier score
-- against the actual result and against a naive "league base rates" forecast.
with team_matches as (
    select * from {{ ref('fct_team_matches') }}
),

with_ratings as (
    select
        team_matches.match_id,
        team_matches.club_id,
        team_matches.is_home,
        team_matches.result,
        team_matches.kickoff_at,
        own.rating as rating_before,
        opp.rating as opponent_rating_before
    from team_matches
    asof inner join {{ ref('int_elo_history') }} as own
        on
            team_matches.club_id = own.club_id
            and team_matches.kickoff_at > own.rated_at
    asof inner join {{ ref('int_elo_history') }} as opp
        on
            team_matches.opponent_club_id = opp.club_id
            and team_matches.kickoff_at > opp.rated_at
),

base_rates as (
    select
        is_home,
        avg(cast(result = 'W' as double)) as base_win,
        avg(cast(result = 'D' as double)) as base_draw
    from team_matches
    group by is_home
),

forecasts as (
    select
        with_ratings.*,
        1.0 / (1.0 + power(
            10.0,
            (
                with_ratings.opponent_rating_before
                - with_ratings.rating_before
                - case
                    when with_ratings.is_home then {{ var('elo_home_advantage') }}
                    else -{{ var('elo_home_advantage') }}
                end
            ) / 400.0
        )) as expected_score,
        base_rates.base_win,
        base_rates.base_draw
    from with_ratings
    inner join base_rates on with_ratings.is_home = base_rates.is_home
),

probabilities as (
    -- Convert the expected score into win/draw/loss using the league draw rate.
    select
        *,
        greatest(0.02, expected_score - base_draw / 2) as p_win,
        base_draw as p_draw,
        greatest(0.02, 1 - expected_score - base_draw / 2) as p_loss
    from forecasts
)

select
    match_id,
    club_id,
    is_home,
    kickoff_at,
    result,
    round(rating_before, 1) as rating_before,
    round(opponent_rating_before, 1) as opponent_rating_before,
    round(p_win, 4) as p_win,
    round(p_draw, 4) as p_draw,
    round(p_loss, 4) as p_loss,
    round(
        power(p_win - cast(result = 'W' as integer), 2)
        + power(p_draw - cast(result = 'D' as integer), 2)
        + power(p_loss - cast(result = 'L' as integer), 2),
        4
    ) as brier_elo,
    round(
        power(base_win - cast(result = 'W' as integer), 2)
        + power(base_draw - cast(result = 'D' as integer), 2)
        + power(1 - base_win - base_draw - cast(result = 'L' as integer), 2),
        4
    ) as brier_base_rates
from probabilities

-- Club strength ratings, updated match by match in kick-off order with a recursive CTE.
--
-- The state carried between steps is the whole league's ratings as one list (index = club_id,
-- so club ids must be 1..N with no gaps; a singular test checks this). Each step applies one
-- result with a World Football Elo style update:
--   expected = 1 / (1 + 10 ^ ((away - home - home_advantage) / 400))
--   delta    = K * (ln(|goal difference| + 1) + 1) * (actual - expected)
{%- set k_factor = var('elo_k') -%}
{%- set home_advantage = var('elo_home_advantage') -%}
{%- set home_rating = "elo.ratings[matches.home_club_id]" -%}
{%- set away_rating = "elo.ratings[matches.away_club_id]" -%}
{%- set expected_home -%}
    (1.0 / (1.0 + power(10.0, ({{ away_rating }} - {{ home_rating }} - {{ home_advantage }}) / 400.0)))
{%- endset -%}
{%- set actual_home -%}
    (case
        when matches.home_goals > matches.away_goals then 1.0
        when matches.home_goals = matches.away_goals then 0.5
        else 0.0
    end)
{%- endset -%}
{%- set delta -%}
    ({{ k_factor }} * (ln(abs(matches.home_goals - matches.away_goals) + 1) + 1)
    * ({{ actual_home }} - {{ expected_home }}))
{%- endset %}

with recursive matches as (
    select
        stats.match_id,
        stats.kickoff_at,
        stats.club_id as home_club_id,
        stats.opponent_club_id as away_club_id,
        stats.goals_for as home_goals,
        stats.goals_against as away_goals,
        row_number() over (order by stats.kickoff_at, stats.match_id) as seq
    from {{ ref('int_team_match_stats') }} as stats
    where stats.is_home
),

initial as (
    select list(cast(1500.0 as double) order by club_id) as ratings
    from {{ ref('stg_clubs') }}
),

elo (seq, match_id, home_before, away_before, expected_home, ratings) as (
    select
        cast(0 as bigint) as seq,
        cast(null as integer) as match_id,
        cast(null as double) as home_before,
        cast(null as double) as away_before,
        cast(null as double) as expected_home,
        initial.ratings
    from initial
    union all
    select
        matches.seq,
        matches.match_id,
        {{ home_rating }} as home_before,
        {{ away_rating }} as away_before,
        {{ expected_home }} as expected_home,
        -- SQLFluff 3.5 cannot parse DuckDB 2.0's `lambda` keyword, so linting skips this call.
        -- noqa: disable=all
        list_transform(
            elo.ratings,
            lambda rating, club_index: case
                when club_index = matches.home_club_id then rating + {{ delta }}
                when club_index = matches.away_club_id then rating - {{ delta }}
                else rating
            end
        ) as ratings
    -- noqa: enable=all
    from elo
    inner join matches on matches.seq = elo.seq + 1
)

select
    elo.seq,
    elo.match_id,
    matches.kickoff_at,
    matches.home_club_id,
    matches.away_club_id,
    round(elo.home_before, 2) as home_rating_before,
    round(elo.away_before, 2) as away_rating_before,
    round(elo.expected_home, 4) as expected_home_score,
    round(elo.ratings[matches.home_club_id], 2) as home_rating_after,
    round(elo.ratings[matches.away_club_id], 2) as away_rating_after,
    round(list_sum(elo.ratings) / len(elo.ratings), 6) as league_mean_rating
from elo
inner join matches on elo.match_id = matches.match_id

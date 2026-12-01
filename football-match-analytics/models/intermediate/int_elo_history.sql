-- Ratings as a time series per club: one row each time a rating changes, plus the starting
-- 1500 at the season start. Consumers look ratings up "as of" a moment with an ASOF join.
with ratings as (
    select * from {{ ref('int_elo_ratings') }}
)

select
    club_id,
    cast(date '{{ var("season_start") }}' - to_days(30) as timestamp) as rated_at,
    1500.0 as rating,
    cast(null as integer) as match_id
from {{ ref('stg_clubs') }}
union all
select
    home_club_id as club_id,
    kickoff_at + interval 2 hour as rated_at,
    home_rating_after as rating,
    match_id
from ratings
union all
select
    away_club_id as club_id,
    kickoff_at + interval 2 hour as rated_at,
    away_rating_after as rating,
    match_id
from ratings

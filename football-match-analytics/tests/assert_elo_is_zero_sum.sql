-- Elo only moves points between the two clubs in a match, so the league mean stays at 1500.
select
    seq,
    league_mean_rating
from {{ ref('int_elo_ratings') }}
where abs(league_mean_rating - 1500) > 0.0001

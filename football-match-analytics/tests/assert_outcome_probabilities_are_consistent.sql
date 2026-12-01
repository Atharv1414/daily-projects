-- Win/draw/loss probabilities sum to one, and the two sides' expected points per match sum to
-- between 2 (certain draw) and 3 (certain decisive result).
select
    team_matches.match_id,
    sum(team_matches.expected_points) as match_expected_points
from {{ ref('fct_team_matches') }} as team_matches
group by team_matches.match_id
having
    sum(team_matches.expected_points) < 2 - 0.01
    or sum(team_matches.expected_points) > 3 + 0.01
    or max(abs(team_matches.p_win + team_matches.p_draw + team_matches.p_loss - 1)) > 0.001

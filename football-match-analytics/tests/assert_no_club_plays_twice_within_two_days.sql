select
    club_id,
    match_id,
    rest_days
from {{ ref('fct_team_matches') }}
where rest_days < 2

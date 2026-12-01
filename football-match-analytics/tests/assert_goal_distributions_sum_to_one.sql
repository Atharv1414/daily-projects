select
    match_id,
    club_id,
    sum(probability) as total_probability
from {{ ref('int_goal_distributions') }}
group by match_id, club_id
having abs(sum(probability) - 1.0) > 1e-9

-- Team-match fact with expected points.
--
-- Expected points come from the two goal distributions: P(win) is the probability that our goal
-- count exceeds the opponent's, assuming the two sides' chances are independent.
with stats as (
    select * from {{ ref('int_team_match_stats') }}
),

distributions as (
    select * from {{ ref('int_goal_distributions') }}
),

outcome_probabilities as (
    select
        own.match_id,
        own.club_id,
        sum(case when own.goals > opp.goals then own.probability * opp.probability end)
            as p_win,
        sum(case when own.goals = opp.goals then own.probability * opp.probability end)
            as p_draw,
        sum(case when own.goals < opp.goals then own.probability * opp.probability end)
            as p_loss
    from distributions as own
    inner join {{ ref('int_team_matches') }} as spine
        on own.match_id = spine.match_id and own.club_id = spine.club_id
    inner join distributions as opp
        on own.match_id = opp.match_id and spine.opponent_club_id = opp.club_id
    group by own.match_id, own.club_id
)

select
    stats.*,
    round(probs.p_win, 4) as p_win,
    round(probs.p_draw, 4) as p_draw,
    round(probs.p_loss, 4) as p_loss,
    round({{ var('win_points') }} * probs.p_win + probs.p_draw, 3) as expected_points,
    stats.played_date - lag(stats.played_date) over (
        partition by stats.club_id order by stats.kickoff_at
    ) as rest_days,
    row_number() over (partition by stats.club_id order by stats.kickoff_at) as club_match_no
from stats
inner join outcome_probabilities as probs
    on stats.match_id = probs.match_id and stats.club_id = probs.club_id

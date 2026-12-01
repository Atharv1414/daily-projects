-- Probability of scoring exactly k goals in a match, from the xG of each shot taken.
--
-- Treating shots as independent Bernoulli trials, the goal count follows a Poisson-binomial
-- distribution. A recursive CTE folds the shots in one at a time, carrying the whole
-- distribution as a list:  new[k] = old[k] * (1 - p) + old[k - 1] * p.
with recursive shots as (
    select
        match_id,
        club_id,
        xg,
        row_number() over (partition by match_id, club_id order by event_id) as shot_no
    from {{ ref('int_shots') }}
),

spine as (
    select
        match_id,
        club_id
    from {{ ref('int_team_matches') }}
),

folded (match_id, club_id, shot_no, distribution) as (
    select
        match_id,
        club_id,
        cast(0 as bigint) as shot_no,
        [cast(1.0 as double)] as distribution
    from spine
    union all
    select
        folded.match_id,
        folded.club_id,
        shots.shot_no,
        -- SQLFluff 3.5 cannot parse DuckDB 2.0's `lambda` keyword, so linting skips this call.
        -- noqa: disable=all
        list_transform(
            list_append(folded.distribution, cast(0.0 as double)),
            lambda prob, k: prob * (1 - shots.xg)
            + case when k > 1 then folded.distribution[k - 1] * shots.xg else 0 end
        ) as distribution
        -- noqa: enable=all
    from folded
    inner join shots
        on
            folded.match_id = shots.match_id
            and folded.club_id = shots.club_id
            and shots.shot_no = folded.shot_no + 1
),

final_distribution as (
    select
        match_id,
        club_id,
        shot_no as shots_folded,
        distribution
    from folded
    qualify row_number() over (partition by match_id, club_id order by shot_no desc) = 1
)

select
    final_distribution.match_id,
    final_distribution.club_id,
    final_distribution.shots_folded,
    cast(goal_index.k as integer) - 1 as goals,
    final_distribution.distribution[goal_index.k] as probability
from final_distribution
cross join
    unnest(range(1, len(final_distribution.distribution) + 1)) as goal_index (k)

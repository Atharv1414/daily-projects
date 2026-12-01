-- Does a short turnaround hurt? Rest days since each club's previous match, bucketed, with the
-- mean xG difference and a normal-approximation 95% confidence interval.
with matches as (
    select
        *,
        case
            when rest_days <= 4 then '2-4 days'
            when rest_days <= 6 then '5-6 days'
            when rest_days <= 8 then '7-8 days'
            else '9+ days'
        end as rest_bucket
    from {{ ref('fct_team_matches') }}
    where rest_days is not null
)

select
    rest_bucket,
    count(*) as matches,
    round(avg(points), 2) as points_per_game,
    round(avg(xg_for - xg_against), 3) as mean_xg_difference,
    round(stddev_samp(xg_for - xg_against) / sqrt(count(*)), 3) as standard_error,
    round(avg(xg_for - xg_against) - 1.96 * stddev_samp(xg_for - xg_against) / sqrt(count(*)), 3)
        as ci_low,
    round(avg(xg_for - xg_against) + 1.96 * stddev_samp(xg_for - xg_against) / sqrt(count(*)), 3)
        as ci_high
from matches
group by rest_bucket
order by rest_bucket

-- X-bar and R control chart for fill, with the Western Electric rules. The limits come from each
-- line's own baseline weeks and then stay frozen; recalculating them every day would teach the
-- chart to accept a drift. A2 and D4 are the published constants for subgroups of five.
with baseline as (
    select
        line_id,
        avg(mean_ml) as centre_ml,
        avg(range_ml) as mean_range_ml,
        0.577 * avg(range_ml) / 3 as sigma_of_mean,
        2.114 * avg(range_ml) as range_limit_ml
    from {{ ref('stg_fill_checks') }}
    where
        checked_utc
        < timestamp '{{ var("start_date") }}' + interval {{ var('spc_baseline_days') }} day
    group by line_id
),

scored as (
    select
        checks.line_id,
        checks.checked_utc,
        checks.mean_ml,
        checks.range_ml,
        baseline.centre_ml,
        baseline.range_limit_ml,
        baseline.centre_ml - 3 * baseline.sigma_of_mean as lower_limit_ml,
        baseline.centre_ml + 3 * baseline.sigma_of_mean as upper_limit_ml,
        (checks.mean_ml - baseline.centre_ml) / baseline.sigma_of_mean as z,
        row_number() over (partition by checks.line_id order by checks.checked_utc) as check_no
    from {{ ref('stg_fill_checks') }} as checks
    inner join baseline on checks.line_id = baseline.line_id
),

ruled as (
    select
        *,
        abs(z) > 3 as rule_1,
        (z > 2 and count_if(z > 2) over last_3 >= 2)
        or (z < -2 and count_if(z < -2) over last_3 >= 2) as rule_2,
        (z > 1 and count_if(z > 1) over last_5 >= 4)
        or (z < -1 and count_if(z < -1) over last_5 >= 4) as rule_3,
        count_if(z > 0) over last_8 = 8 or count_if(z < 0) over last_8 = 8 as rule_4,
        range_ml > range_limit_ml as range_rule
    from scored
    window
        last_3 as (partition by line_id order by check_no rows 2 preceding),
        last_5 as (partition by line_id order by check_no rows 4 preceding),
        last_8 as (partition by line_id order by check_no rows 7 preceding)
)

select
    *,
    rule_1 or rule_2 or rule_3 or rule_4 as mean_signal
from ruled

-- Is a line slowing down? A straight line through its weekly running speed, with the fit.
-- Micro-stops are left out, so this is about speed while the line really runs.
with weekly as (
    select
        line_id,
        date_diff('week', min(week_start) over (), week_start) as week_no,
        sum(output_seconds) / sum(run_seconds - micro_stop_seconds) as speed
    from (
        select
            line_id,
            week_start,
            sum(output_seconds * ideal_units_per_second / original_units_per_second)
                as output_seconds,
            sum(run_seconds) as run_seconds,
            sum(micro_stop_seconds) as micro_stop_seconds
        from {{ ref('fct_shift_oee') }}
        group by line_id, week_start
    )
    group by line_id, week_start
)

select
    line_id,
    count(*) as weeks,
    regr_intercept(speed, week_no) as speed_at_start,
    regr_slope(speed, week_no) as change_per_week,
    regr_r2(speed, week_no) as r_squared
from weekly
group by line_id

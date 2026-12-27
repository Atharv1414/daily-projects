-- Each run comes after the one before, on a working day, with its cut-off before it.
select *
from (
    select
        runs.*,
        days.is_working_day as is_on_working_day,
        lag(runs.run_on) over (
            partition by runs.settlement_date order by runs.run_order
        ) as previous_run_on
    from {{ ref('int_run_calendar') }} as runs
    inner join {{ ref('int_working_days') }} as days on runs.run_on = days.calendar_date
) as sequenced
where not is_on_working_day or cutoff_on >= run_on or run_on <= previous_run_on

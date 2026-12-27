-- When each day is settled, each time, and the last day on which data could still be taken in.
-- Only runs published by the as_at date exist yet.
with scheduled as (
    select
        settled.calendar_date as settlement_date,
        runs.run_code,
        runs.run_order,
        published.calendar_date as run_on,
        cutoff.calendar_date as cutoff_on
    from {{ ref('int_working_days') }} as settled
    cross join {{ ref('settlement_runs') }} as runs
    inner join {{ ref('int_working_days') }} as published
        on
            settled.working_day_no + runs.working_days = published.working_day_no
            and published.is_working_day
    inner join {{ ref('int_working_days') }} as cutoff
        on
            published.working_day_no - {{ var('cutoff_working_days') }} = cutoff.working_day_no
            and cutoff.is_working_day
    where
        settled.calendar_date >= date '{{ var("start_date") }}'
        and settled.calendar_date < date '{{ var("start_date") }}' + {{ var('days') }}
)

select * from scheduled
where run_on <= date '{{ var("as_at") }}'

-- Calendar with a running count of working days. A weekend day has the number of the Friday before.
with days as (
    select cast(unnest(generate_series(
        timestamp '{{ var("start_date") }}' - interval 14 day,
        timestamp '{{ var("start_date") }}' + to_days({{ var('days') }} + 480),
        interval 1 day
    )) as date) as calendar_date
),

flagged as (
    select
        days.calendar_date,
        isodow(days.calendar_date) <= 5 and holidays.holiday_on is null as is_working_day
    from days
    left join {{ ref('bank_holidays') }} as holidays on days.calendar_date = holidays.holiday_on
)

select
    calendar_date,
    is_working_day,
    count_if(is_working_day) over (order by calendar_date) as working_day_no
from flagged

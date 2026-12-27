-- Half-hours are cut in UTC and numbered by UK date, so a day has 48 of them, except the day the
-- clocks go back, which has 50. Nothing here mentions that day.
with half_hours as (
    select unnest(generate_series(
        timestamp '{{ var("start_date") }}' - interval 1 day,
        timestamp '{{ var("start_date") }}' + to_days({{ var('days') }} + 1),
        interval 30 minute
    )) as starts_utc
),

in_uk_time as (
    select
        starts_utc,
        timezone('Europe/London', timezone('UTC', starts_utc)) as starts_uk
    from half_hours
)

select
    cast(starts_uk as date) as settlement_date,
    cast(row_number() over (
        partition by cast(starts_uk as date) order by starts_utc
    ) as integer) as period_no,
    starts_utc,
    hour(starts_uk) + minute(starts_uk) / 60.0 as local_hour,
    isodow(starts_uk) >= 6 as is_weekend
from in_uk_time
where
    cast(starts_uk as date) >= date '{{ var("start_date") }}'
    and cast(starts_uk as date) < date '{{ var("start_date") }}' + {{ var('days') }}

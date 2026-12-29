-- Which season band each night falls in, built from the week of the year and the English school
-- holidays. A recursive walk down the calendar rather than a join to a date table: the bands run
-- in runs of whole weeks, and the walk makes the run boundaries explicit.
with recursive calendar (stay_date) as (
    select date '2024-11-01' as stay_date
    union all
    select stay_date + interval 1 day
    from calendar
    where stay_date < date '2027-12-31'
),

marked as (
    select
        cast(stay_date as date) as stay_date,
        extract(week from stay_date) as iso_week,
        extract(month from stay_date) as month_number,
        extract(dow from stay_date) as day_of_week,
        -- English school holidays, to the week: the half terms, Easter and the summer.
        case
            when extract(month from stay_date) = 8 then true
            when extract(month from stay_date) = 7 and extract(day from stay_date) >= 20
                then true
            when extract(week from stay_date) in (8, 15, 16, 22, 44, 52, 1) then true
            else false
        end as is_school_holiday
    from calendar
)

select
    stay_date,
    iso_week,
    month_number,
    day_of_week,
    is_school_holiday,
    case
        when month_number = 8 or iso_week in (15, 16, 31, 32, 33) then 'PEAK'
        when is_school_holiday or iso_week between 25 and 36 then 'HIGH'
        when iso_week between 14 and 42 then 'MID'
        else 'LOW'
    end as season_band
from marked

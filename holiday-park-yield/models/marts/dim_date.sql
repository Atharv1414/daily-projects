-- The trading calendar. `week_of_season` numbers the Saturday weeks from each park's opening, so
-- week 23 of 2026 lines up with week 23 of 2025 even though the dates differ.
with weeks as (
    select
        stay_date,
        iso_week,
        month_number,
        day_of_week,
        is_weekend,
        is_school_holiday,
        season_band,
        trading_week_start,
        case
            when month_number >= 2 then extract(year from stay_date)
            else extract(year from stay_date) - 1
        end as season_year
    from {{ ref('stg_season_nights') }}
)

select
    stay_date,
    iso_week,
    month_number,
    day_of_week,
    is_weekend,
    is_school_holiday,
    season_band,
    trading_week_start,
    season_year,
    dense_rank() over (
        partition by season_year order by trading_week_start
    ) as week_of_season,
    strftime(stay_date, '%Y-%m') as month_key,
    strftime(stay_date, '%b %Y') as month_label
from weeks
where season_year in (2025, 2026)

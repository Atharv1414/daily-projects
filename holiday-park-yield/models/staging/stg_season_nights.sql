-- One row per night of the calendar, with its season band and the trading week it belongs to.
-- Holiday park weeks run Saturday to Saturday, so the week a night belongs to is the Saturday on
-- or before it, not the ISO Monday week.
select
    stay_date,
    iso_week,
    month_number,
    day_of_week,
    is_school_holiday,
    season_band,
    stay_date - cast((day_of_week + 1) % 7 as integer) as trading_week_start,
    day_of_week in (5, 6) as is_weekend
from {{ ref('raw_season_weeks') }}

-- The latest weather report at the departure airport at scheduled departure time. Reports
-- are hourly with gaps, so this is an ASOF join, not an equality join on the hour.
select
    f.flight_id,
    w.observed_at,
    w.wind_kt,
    w.gust_kt,
    w.visibility_m,
    w.present_weather,
    w.visibility_band,
    w.wind_band,
    {{ minutes_between('w.observed_at', 'f.sched_out_utc') }} as report_age_min
from {{ ref('int_flights') }} as f
asof left join {{ ref('stg_weather') }} as w
    on f.origin = w.iata and f.sched_out_utc >= w.observed_at

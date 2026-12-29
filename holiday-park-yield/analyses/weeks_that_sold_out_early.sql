-- Weeks that were full a long way out were under-priced. The question is not whether they sold,
-- but how early: a week at 95% of its final position twelve weeks out had nothing left to sell.
select
    parks.park_name,
    pace.trading_week_start,
    pace.final_nights,
    max(pace.pct_of_final_nights) filter (where pace.weeks_out = 12) as pct_at_12_weeks,
    max(pace.pct_of_final_nights) filter (where pace.weeks_out = 20) as pct_at_20_weeks,
    round(
        max(yield_kpis.occupancy_pct), 1
    ) as park_season_occupancy_pct
from {{ ref('fct_pace_weekly') }} as pace
inner join {{ ref('dim_park') }} as parks
    on pace.park_id = parks.park_id and pace.season_year = parks.season_year
inner join {{ ref('mart_yield_summary') }} as yield_kpis
    on
        cast(pace.park_id as varchar) = yield_kpis.park_key
        and pace.season_year = yield_kpis.season_year
        and yield_kpis.is_all_grades = 1
        and yield_kpis.is_whole_season = 1
where pace.season_year = 2026 and pace.final_nights > 200
group by parks.park_name, pace.trading_week_start, pace.final_nights
having max(pace.pct_of_final_nights) filter (where pace.weeks_out = 12) > 85
order by pct_at_12_weeks desc
limit 15

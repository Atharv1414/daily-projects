-- The last snapshot before a week starts is that week's final position by definition, so the
-- percentage of final has to be exactly 100 there. Anything else means the window function that
-- carries the final figure across the snapshots has drifted.
select
    park_id,
    season_year,
    trading_week_start,
    pct_of_final_nights
from {{ ref('fct_pace_weekly') }}
where weeks_out = 0 and final_nights > 0 and pct_of_final_nights <> 100.0

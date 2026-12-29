-- The group oversells grade for grade at peak and moves guests up on arrival. A few per cent is
-- the business running hot; more than five would mean the inventory model is wrong.
select
    season_year,
    sum(units_overbooked) as overbooked,
    sum(nights_sold) as sold
from {{ ref('fct_occupancy_night') }}
group by season_year
having sum(units_overbooked) > 0.05 * sum(nights_sold)

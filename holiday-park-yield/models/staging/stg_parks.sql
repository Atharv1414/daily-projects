-- Parks, with each season's opening window. The 2025 season is the same window shifted by 52
-- weeks, so that a week of trade is compared with the week that behaved like it, not with the
-- same calendar dates.
with seasons as (
    select unnest([2025, 2026]) as season_year
)

select
    parks.park_id,
    parks.park_name,
    parks.county,
    parks.region,
    parks.is_coastal,
    seasons.season_year,
    parks.season_opens_on
    - case when seasons.season_year = 2025 then 364 else 0 end as season_opens_on,
    parks.season_closes_on
    - case when seasons.season_year = 2025 then 364 else 0 end as season_closes_on
from {{ ref('raw_parks') }} as parks
cross join seasons

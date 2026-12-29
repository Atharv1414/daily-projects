-- How much there was to sell: lettable units by park, grade and night, counted only while the
-- park is open. Everything divided by capacity downstream divides by this.
select
    units.park_id,
    units.unit_grade,
    nights.stay_date,
    nights.trading_week_start,
    nights.season_band,
    nights.is_weekend,
    nights.is_school_holiday,
    parks.season_year,
    count(*) as units_available
from {{ ref('stg_units') }} as units
inner join {{ ref('stg_parks') }} as parks on units.park_id = parks.park_id
inner join {{ ref('stg_season_nights') }} as nights
    on nights.stay_date between parks.season_opens_on and parks.season_closes_on
where units.is_lettable
group by
    units.park_id,
    units.unit_grade,
    nights.stay_date,
    nights.trading_week_start,
    nights.season_band,
    nights.is_weekend,
    nights.is_school_holiday,
    parks.season_year

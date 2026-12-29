-- Conformed grade dimension: one row per park and grade, with what there is to sell.
select
    units.park_id,
    parks.park_name,
    units.unit_grade,
    units.grade_name,
    max(units.sleeps) as sleeps,
    count(*) as units_total,
    count(*) filter (where units.is_lettable) as units_lettable,
    count(*) filter (where not units.is_lettable) as units_owner_occupied
from {{ ref('stg_units') }} as units
inner join {{ ref('dim_park') }} as parks
    on units.park_id = parks.park_id and parks.season_year = 2026
group by units.park_id, parks.park_name, units.unit_grade, units.grade_name

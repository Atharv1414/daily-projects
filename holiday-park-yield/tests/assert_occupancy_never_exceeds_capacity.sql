-- Occupancy is a share of capacity, so it can never be above it. Overbooking is carried in its
-- own column instead.
select
    park_id,
    unit_grade,
    stay_date,
    units_available,
    units_occupied
from {{ ref('fct_occupancy_night') }}
where units_occupied > units_available or occupancy_pct > 100.0

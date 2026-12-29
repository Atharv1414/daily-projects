-- Nobody can arrive at a closed park, and nobody can still be there after it shuts.
select
    bookings.booking_ref,
    bookings.park_id,
    bookings.arrival_date,
    bookings.departure_date,
    parks.season_opens_on,
    parks.season_closes_on
from {{ ref('fct_booking') }} as bookings
inner join {{ ref('dim_park') }} as parks
    on bookings.park_id = parks.park_id and bookings.season_year = parks.season_year
where
    bookings.arrival_date < parks.season_opens_on
    or bookings.departure_date > parks.season_closes_on + 1

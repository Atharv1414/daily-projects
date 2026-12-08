-- Latest booking snapshot per flight.
select
    flight_id,
    snapshot_at,
    pax_booked
from {{ ref('raw_bookings') }}
qualify row_number() over (partition by flight_id order by snapshot_at desc) = 1

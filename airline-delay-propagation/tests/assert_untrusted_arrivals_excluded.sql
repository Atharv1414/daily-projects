-- Flights with an impossible ACARS sequence keep their departure but never count towards
-- arrival punctuality.
select
    f.flight_id,
    f.arr_delay_min
from {{ ref('fct_flights') }} as f
inner join {{ ref('int_oooi_quarantine') }} as q on f.flight_id = q.flight_id
where f.arr_delay_min is not null or f.is_on_time_arrival is not null

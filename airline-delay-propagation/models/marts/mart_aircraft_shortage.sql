-- Cancellations because no serviceable aircraft of the right type was at the base: planned
-- maintenance checks versus unplanned aircraft-on-ground, by base and type.
select
    f.base,
    f.aircraft_type,
    f.cancel_reason,
    count(*) as sectors_cancelled,
    count(distinct f.flight_date) as days_affected,
    sum(f.pax_booked) as passengers_disrupted,
    min(f.flight_date) as first_day,
    max(f.flight_date) as last_day
from {{ ref('fct_flights') }} as f
where f.cancel_reason in ('maintenance check', 'aircraft on ground')
group by f.base, f.aircraft_type, f.cancel_reason

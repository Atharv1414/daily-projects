-- Flights whose ACARS times cannot be trusted. Their departure time is still used, but their
-- arrival is not, so they are excluded from arrival punctuality and from delay propagation.
select
    flight_id,
    tail,
    actual_out_utc,
    actual_off_utc,
    actual_on_utc,
    actual_in_utc,
    time_quality as reason
from {{ ref('int_flight_times') }}
where time_quality in ('invalid sequence', 'missing block times')

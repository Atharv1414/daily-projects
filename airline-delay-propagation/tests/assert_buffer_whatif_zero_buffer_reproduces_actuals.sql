-- With no extra buffer the replay must give exactly the punctuality actually achieved on the
-- same aircraft-days: proof that the recursion models the operation faithfully.
with usable_days as (
    select
        tail,
        flight_date
    from {{ ref('fct_flights') }}
    where not is_cancelled
    group by tail, flight_date
    having bool_and(actual_block_min is not null and primary_min is not null)
),

actual as (
    select
        round(100.0 * avg(cast(f.is_on_time_arrival as integer)), 2) as otp15_arrival_pct,
        count(*) as sectors
    from {{ ref('fct_flights') }} as f
    inner join usable_days as u on f.tail = u.tail and f.flight_date = u.flight_date
    where not f.is_cancelled
)

select
    w.strategy,
    w.otp15_arrival_pct,
    a.otp15_arrival_pct as actual_otp15_arrival_pct
from {{ ref('mart_turnaround_buffer_whatif') }} as w
cross join actual as a
where w.buffer_min = 0 and (w.otp15_arrival_pct <> a.otp15_arrival_pct or w.sectors <> a.sectors)

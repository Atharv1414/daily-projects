-- Booked passengers per flight from the reservations system, snapshotted the day before
-- departure. ~2% of flights also have an older, lower snapshot that must be ignored.
with seat_counts as (
    select distinct
        aircraft_type,
        seats
    from {{ ref('aircraft') }}
),

flights as (
    select
        p.flight_id,
        p.flight_date,
        a.seats,
        0.58
        + case
            when month(p.flight_date) in (6, 7, 8) then 0.22 when
                month(p.flight_date) in (5, 9)
                then 0.12
            else 0
        end
        + case when dayofweek(p.flight_date) in (1, 5) then 0.08 else 0 end
        + 0.16 * ({{ unit_random('p.flight_id', 'load') }} - 0.5) as load_factor
    from {{ ref('gen_flight_plan') }} as p
    inner join seat_counts as a on p.aircraft_type = a.aircraft_type
)

select
    flight_id,
    cast(flight_date as timestamp) - interval 1 day as snapshot_at,
    cast(least(seats, greatest(0, round(seats * load_factor))) as integer) as pax_booked
from flights
union all
select
    flight_id,
    cast(flight_date as timestamp) - interval 9 day as snapshot_at,
    cast(least(seats, greatest(0, round(seats * load_factor * 0.7))) as integer) as pax_booked
from flights
where {{ unit_random('flight_id', 'old_snapshot') }} < 0.02

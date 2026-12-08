-- Runs of consecutive late departures (more than 15 minutes) on the same aircraft and day:
-- a classic gaps-and-islands problem. A chain that ends before the aircraft's last sector
-- means the schedule recovered.
with flagged as (
    select
        tail,
        flight_date,
        base,
        sector_seq,
        flight_id,
        dep_delay_pos_min,
        dep_delay_pos_min > {{ var('otp_threshold_minutes') }} as is_late,
        max(sector_seq) over (partition by tail, flight_date) as sectors_flown
    from {{ ref('int_rotations') }}
),

islands as (
    select
        *,
        sector_seq - row_number() over (
            partition by tail, flight_date, is_late order by sector_seq
        ) as island
    from flagged
)

select
    tail,
    flight_date,
    base,
    min(sector_seq) as first_sector,
    max(sector_seq) as last_sector,
    count(*) as chain_length,
    arg_min(flight_id, sector_seq) as first_flight_id,
    max(dep_delay_pos_min) as worst_delay_min,
    sum(dep_delay_pos_min) as delay_minutes,
    max(sector_seq) < any_value(sectors_flown) as recovered_same_day,
    any_value(sectors_flown) as sectors_flown
from islands
where is_late
group by tail, flight_date, base, island

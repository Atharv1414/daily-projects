-- Route scorecard, with schedule adequacy: how often the scheduled block time was not enough.
with flights as (
    select * from {{ ref('fct_flights') }}
),

by_route as (
    select
        route,
        any_value(distance_km) as distance_km,
        count(*) as flights_scheduled,
        round(100.0 * avg(cast(is_cancelled as integer)), 2) as cancellation_pct,
        round(100.0 * avg(cast(is_on_time_arrival as integer)), 1) as otp15_arrival_pct,
        round(avg(arr_delay_min), 1) as avg_arr_delay_min,
        round(quantile_cont(arr_delay_min, 0.9), 1) as p90_arr_delay_min,
        round(avg(sched_block_min), 1) as sched_block_min,
        round(median(actual_block_min), 1) as median_actual_block_min,
        round(100.0 * avg(cast(actual_block_min > sched_block_min as integer)), 1)
            as block_overrun_pct,
        round(sum(primary_min) / nullif(count(*) filter (where not is_cancelled), 0), 2)
            as primary_min_per_flight,
        round(sum(reactionary_min) / nullif(count(*) filter (where not is_cancelled), 0), 2)
            as reactionary_min_per_flight
    from flights
    group by route
)

select
    *,
    rank() over (order by otp15_arrival_pct asc) as otp_rank_worst_first,
    round(otp15_arrival_pct - avg(otp15_arrival_pct) over (), 1) as otp_vs_network_avg_pp
from by_route

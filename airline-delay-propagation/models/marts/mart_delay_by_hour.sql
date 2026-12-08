-- How delay builds up through the day: average departure delay by scheduled hour, split into
-- new and knock-on minutes.
select
    sched_dep_hour_local,
    count(*) as flights,
    round(avg(dep_delay_min), 2) as avg_dep_delay_min,
    round(avg(primary_min), 2) as avg_primary_min,
    round(avg(reactionary_min), 2) as avg_reactionary_min,
    round(100.0 * avg(cast(is_on_time_departure as integer)), 1) as otp15_departure_pct,
    round(100.0 * avg(cast(is_on_time_arrival as integer)), 1) as otp15_arrival_pct
from {{ ref('fct_flights') }}
where not is_cancelled and decomposition_status <> 'inbound times unusable'
group by sched_dep_hour_local

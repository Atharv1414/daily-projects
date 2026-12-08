-- How long runs of late departures last, and how often the day recovers before the last sector.
select
    coalesce(base, 'ALL') as base,
    coalesce(cast(chain_length as varchar), 'ALL') as chain_length,
    count(*) as chains,
    round(100.0 * avg(cast(recovered_same_day as integer)), 1) as recovered_same_day_pct,
    round(avg(worst_delay_min), 1) as avg_worst_delay_min,
    round(sum(delay_minutes), 0) as delay_minutes
from {{ ref('int_delay_chains') }}
group by cube(base, chain_length)

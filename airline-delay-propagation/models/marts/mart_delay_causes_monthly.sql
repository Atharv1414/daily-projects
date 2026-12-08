-- Departure delay minutes by root cause and month, with subtotals per month and a grand
-- total (ROLLUP). Every delayed minute appears exactly once, under the root that caused it.
with attributed as (
    select
        d.year_month,
        a.root_cause,
        a.hops,
        a.minutes
    from {{ ref('int_delay_attribution') }} as a
    inner join {{ ref('dim_date') }} as d on a.flight_date = d.date_day
)

select
    coalesce(year_month, 'ALL') as year_month,
    coalesce(root_cause, 'ALL') as root_cause,
    round(sum(minutes), 0) as delay_minutes,
    round(sum(minutes) filter (where hops = 0), 0) as minutes_where_it_started,
    round(sum(minutes) filter (where hops > 0), 0) as knock_on_minutes,
    round(100.0 * sum(minutes) filter (where hops > 0) / sum(minutes), 1) as knock_on_share_pct
from attributed
group by rollup(year_month, root_cause)

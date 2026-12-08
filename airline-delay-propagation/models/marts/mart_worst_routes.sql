-- The ten least punctual routes and, for each, its single worst month (QUALIFY picks the row).
with route_month as (
    select
        f.route,
        d.year_month,
        count(*) as flights,
        round(100.0 * avg(cast(f.is_on_time_arrival as integer)), 1) as otp15_arrival_pct
    from {{ ref('fct_flights') }} as f
    inner join {{ ref('dim_date') }} as d on f.flight_date = d.date_day
    where not f.is_cancelled
    group by f.route, d.year_month
),

worst_month as (
    select
        route,
        year_month as worst_month,
        otp15_arrival_pct as worst_month_otp15_pct
    from route_month
    qualify row_number() over (partition by route order by otp15_arrival_pct, year_month) = 1
)

select
    r.otp_rank_worst_first,
    r.route,
    r.flights_scheduled,
    r.otp15_arrival_pct,
    r.p90_arr_delay_min,
    r.block_overrun_pct,
    r.reactionary_min_per_flight,
    w.worst_month,
    w.worst_month_otp15_pct
from {{ ref('mart_route_performance') }} as r
inner join worst_month as w on r.route = w.route
qualify row_number() over (order by r.otp15_arrival_pct, r.route) <= 10

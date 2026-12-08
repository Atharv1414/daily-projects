-- Punctuality and reliability at four levels in one table (CUBE, i.e. the grouping sets
-- (base, month), (base), (month) and ()): base by month,
-- base for the year, network by month, and the network total. `grain` says which.
with flights as (
    select
        f.*,
        d.year_month
    from {{ ref('fct_flights') }} as f
    inner join {{ ref('dim_date') }} as d on f.flight_date = d.date_day
    where f.base is not null
)

select
    case
        when grouping(base) = 0 and grouping(year_month) = 0 then 'base x month'
        when grouping(base) = 0 then 'base'
        when grouping(year_month) = 0 then 'month'
        else 'network'
    end as grain,
    coalesce(base, 'ALL') as base,
    coalesce(year_month, 'ALL') as year_month,
    count(*) as flights_scheduled,
    count(*) filter (where is_cancelled) as flights_cancelled,
    round(100.0 * count(*) filter (where is_cancelled) / count(*), 2) as cancellation_pct,
    count(*) filter (where arr_delay_min is not null) as flights_with_arrival,
    round(100.0 * avg(cast(is_on_time_arrival as integer)), 1) as otp15_arrival_pct,
    round(100.0 * avg(cast(is_on_time_departure as integer)), 1) as otp15_departure_pct,
    round(100.0 * avg(cast(is_on_time_departure as integer)) filter (where is_first_sector), 1)
        as first_wave_otp15_pct,
    round(avg(greatest(dep_delay_min, 0)), 2) as avg_dep_delay_min,
    round(sum(reactionary_min) / nullif(sum(reactionary_min + primary_min), 0) * 100, 1)
        as reactionary_share_pct,
    count(*) filter (where is_three_hours_late) as flights_3h_late
from flights
group by cube(base, year_month)

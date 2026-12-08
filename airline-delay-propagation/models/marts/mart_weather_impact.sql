-- Punctuality and cancellations by the weather at the departure airport.
select
    coalesce(visibility_band, 'no report') as visibility_band,
    coalesce(wind_band, 'no report') as wind_band,
    count(*) as flights_scheduled,
    round(100.0 * avg(cast(is_cancelled as integer)), 2) as cancellation_pct,
    round(100.0 * avg(cast(is_on_time_departure as integer)), 1) as otp15_departure_pct,
    round(avg(primary_min), 2) as avg_primary_min,
    round(
        100.0
        * avg(cast(coded_primary_cause = 'weather' as integer)) filter (where primary_min > 0),
        1
    )
        as weather_coded_pct_of_delays
from {{ ref('fct_flights') }}
group by visibility_band, wind_band

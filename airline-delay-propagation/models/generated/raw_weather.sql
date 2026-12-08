-- Hourly weather observations (METAR-style) at every airport, in UTC.
-- National storm days (more likely in winter) raise wind everywhere, most at exposed island
-- airports; fog forms overnight at fog-prone airports, mostly October to February, and lifts
-- some time between 07:00 and 12:00. About 1% of hourly reports are missing, so consumers must
-- take the latest available observation (an ASOF join), not an exact hour match.
with days as (
    select
        flight_date,
        month(flight_date) as month_no,
        {{ unit_random('flight_date', 'storm') }} as storm_draw,
        {{ unit_random('flight_date', 'storm_strength') }} as storm_strength
    from {{ ref('gen_calendar') }}
),

storms as (
    select
        flight_date,
        month_no,
        case
            when storm_draw < case when month_no in (11, 12, 1, 2, 3) then 0.10 else 0.02 end
                then 0.4 + 0.6 * storm_strength
            else 0.0
        end as storm
    from days
),

airport_days as (
    select
        s.flight_date,
        s.month_no,
        s.storm,
        a.iata,
        a.fog_prone,
        a.wind_exposed,
        {{ unit_random("a.iata || s.flight_date", 'fog') }} as fog_draw,
        7 + cast(floor({{ unit_random("a.iata || s.flight_date", 'fog_lift') }} * 6) as integer)
            as fog_lifts_at,
        {{ unit_random("a.iata || s.flight_date", 'base_wind') }} as wind_draw
    from storms as s
    cross join {{ ref('airports') }} as a
),

hourly as (
    select
        d.iata,
        d.flight_date,
        cast(h.range as integer) as hour_utc,
        d.storm,
        d.wind_exposed,
        d.fog_prone,
        d.fog_draw
        < d.fog_prone * case when d.month_no in (10, 11, 12, 1, 2) then 0.22 else 0.05 end
        and cast(h.range as integer) between 3 and d.fog_lifts_at as is_fog,
        d.wind_draw,
        {{ unit_random("d.iata || d.flight_date || h.range", 'hour_noise') }} as hour_noise,
        {{ unit_random("d.iata || d.flight_date || h.range", 'missing') }} as missing_draw,
        {{ unit_random("d.iata || d.flight_date || h.range", 'rain') }} as rain_draw
    from airport_days as d
    cross join range(24) as h
)

select
    iata,
    cast(flight_date as timestamp) + to_hours(hour_utc) as observed_at,
    cast(round(
        6 + 10 * wind_draw + 8 * wind_exposed * hour_noise
        + storm * (22 + 18 * wind_exposed) * (0.7 + 0.3 * sin(hour_utc / 24.0 * pi()))
    ) as integer) as wind_kt,
    cast(round(
        (
            6 + 10 * wind_draw + 8 * wind_exposed * hour_noise
            + storm * (22 + 18 * wind_exposed) * (0.7 + 0.3 * sin(hour_utc / 24.0 * pi()))
        )
        * (1.25 + 0.25 * hour_noise)
    ) as integer) as gust_kt,
    case
        when is_fog then cast(150 + 650 * hour_noise as integer)
        when rain_draw < 0.08 + 0.3 * storm then cast(2500 + 4000 * hour_noise as integer)
        else 9999
    end as visibility_m,
    case
        when is_fog then 'FG'
        when rain_draw < 0.08 + 0.3 * storm then 'RA'
        else 'NSW'
    end as present_weather
from hourly
where missing_draw >= 0.01

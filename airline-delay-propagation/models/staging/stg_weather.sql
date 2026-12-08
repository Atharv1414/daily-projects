select
    iata,
    observed_at,
    wind_kt,
    gust_kt,
    visibility_m,
    present_weather,
    case
        when visibility_m < 800 then 'fog (<800 m)'
        when visibility_m < 5000 then 'reduced (<5 km)'
        else 'good'
    end as visibility_band,
    case
        when gust_kt >= 45 then 'gale (45+ kt)'
        when gust_kt >= 35 then 'strong (35-44 kt)'
        when gust_kt >= 25 then 'fresh (25-34 kt)'
        else 'light (<25 kt)'
    end as wind_band
from {{ ref('raw_weather') }}

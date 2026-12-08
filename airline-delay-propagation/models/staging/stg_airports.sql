with bases as (
    select distinct base from {{ ref('lines_of_flying') }}
)

select
    a.iata,
    a.airport_name,
    a.region,
    a.lat,
    a.lon,
    a.fog_prone,
    a.atc_constrained,
    a.wind_exposed,
    b.base is not null as is_base
from {{ ref('airports') }} as a
left join bases as b on a.iata = b.base

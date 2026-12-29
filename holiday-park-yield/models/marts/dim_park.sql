select
    park_id,
    park_name,
    county,
    region,
    is_coastal,
    season_year,
    season_opens_on,
    season_closes_on,
    date_diff('day', season_opens_on, season_closes_on) + 1 as season_nights
from {{ ref('stg_parks') }}

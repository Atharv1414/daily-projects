-- Daily mean temperature by region: a cooling autumn with spells that last a few days.
with days as (
    select
        range as day_no,
        date '{{ var("start_date") }}' + cast(range as integer) as settlement_date
    from range({{ var('days') }})
)

select
    regions.region_code,
    days.settlement_date,
    round(
        15.5 - 0.13 * days.day_no
        + regions.temperature_offset
        + 2.2 * sin(days.day_no / 4.1)
        + 2.0 * ({{ rnd('days.settlement_date', 'regions.region_code', "'temp'") }} - 0.5),
        1
    ) as mean_temperature_c
from {{ ref('regions') }} as regions
cross join days

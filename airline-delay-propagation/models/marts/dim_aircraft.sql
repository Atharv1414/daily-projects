-- Aircraft with their base history as a type 2 slowly changing dimension: one row per tail
-- per base assignment, valid from its effective date until the day before the next change.
with history as (
    select
        tail,
        cast('{{ var("start_date") }}' as date) as valid_from,
        initial_base as base
    from {{ ref('stg_aircraft') }}
    union all
    select
        tail,
        effective_from as valid_from,
        new_base as base
    from {{ ref('aircraft_base_moves') }}
)

select
    md5(h.tail || '|' || h.valid_from) as aircraft_key,
    h.tail,
    a.aircraft_type,
    a.seats,
    a.min_turn_minutes,
    h.base,
    h.valid_from,
    coalesce(
        lead(h.valid_from) over (partition by h.tail order by h.valid_from) - 1,
        cast('9999-12-31' as date)
    ) as valid_to,
    lead(h.valid_from) over (partition by h.tail order by h.valid_from) is null as is_current
from history as h
inner join {{ ref('stg_aircraft') }} as a on h.tail = a.tail

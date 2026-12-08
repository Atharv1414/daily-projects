-- Which aircraft are serviceable, and where they are based, on each day.
-- Each tail is out for a 7-day maintenance check once a year (in the quieter Nov-Mar period)
-- and unserviceable on about 2.5% of other days (aircraft on ground, AOG).
with base_history as (
    select
        tail,
        cast('1900-01-01' as date) as effective_from,
        initial_base as base
    from {{ ref('aircraft') }}
    union all
    select
        tail,
        effective_from,
        new_base as base
    from {{ ref('aircraft_base_moves') }}
),

tail_days as (
    select
        a.tail,
        a.aircraft_type,
        c.flight_date,
        cast(floor({{ unit_random('a.tail', 'check_start') }} * 120) as integer) as check_offset,
        {{ unit_random("a.tail || c.flight_date", 'aog') }} as aog_draw
    from {{ ref('aircraft') }} as a
    cross join {{ ref('gen_calendar') }} as c
),

with_base as (
    select
        t.*,
        b.base
    from tail_days as t
    asof inner join base_history as b
        on t.tail = b.tail and t.flight_date >= b.effective_from
)

select
    tail,
    aircraft_type,
    flight_date,
    base,
    case
        when
            date_diff('day', cast('{{ var("start_date") }}' as date), flight_date)
            between check_offset and check_offset + 6 then 'maintenance check'
        when aog_draw < 0.025 then 'aircraft on ground'
    end as unavailable_reason
from with_base

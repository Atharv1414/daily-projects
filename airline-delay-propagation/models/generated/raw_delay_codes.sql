-- Delay codes entered by duty managers after each late departure (IATA AHM 730 style).
-- Knock-on delay should be coded 93 (aircraft rotation); new delay gets its cause code.
-- Realistic faults: ~5% of late departures are never coded, ~3% of rotation delays are coded
-- 99 (miscellaneous) instead of 93, and ~4% of primary minutes are rounded to the nearest 5.
with late as (
    select
        a.flight_id,
        a.primary_cause,
        a.primary_min,
        a.reactionary_min,
        {{ unit_random('a.flight_id', 'coding') }} as coding_draw
    from {{ ref('gen_flight_actuals') }} as a
    where a.cancel_reason is null and a.primary_min + a.reactionary_min >= 3
),

codes as (
    select
        flight_id,
        case when coding_draw between 0.05 and 0.08 then '99' else '93' end as delay_code,
        reactionary_min as minutes
    from late
    where coding_draw >= 0.05 and reactionary_min >= 1
    union all
    select
        flight_id,
        case primary_cause
            when 'weather' then '71'
            when 'air traffic control' then '81'
            when 'technical' then '41'
            when 'ground handling' then '32'
            when 'passengers and baggage' then '15'
            when 'crew' then '63'
        end as delay_code,
        case
            when
                coding_draw between 0.08 and 0.12
                then cast(round(primary_min / 5.0) * 5 as integer)
            else primary_min
        end as minutes
    from late
    where coding_draw >= 0.05 and primary_min >= 1
)

select
    row_number() over (order by flight_id, delay_code) as delay_code_id,
    flight_id,
    delay_code,
    minutes
from codes
where minutes > 0

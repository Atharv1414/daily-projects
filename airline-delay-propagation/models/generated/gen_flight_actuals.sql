-- Ground truth for every operated sector: new ("primary") delay by cause, and the actual
-- out/off/on/in times after knock-on ("reactionary") delay from the aircraft's previous sector.
-- The recursion walks each aircraft's day sector by sector: a sector cannot push back before
-- its schedule, nor before the aircraft has arrived and completed the minimum turn.
-- The analysis models never read this table; they rebuild the story from the raw feeds. Tests
-- compare the two.
with recursive plan as (
    select
        p.*,
        date_diff('minute', cast(p.flight_date as timestamp), p.sched_out_utc) as sched_out_min,
        case p.aircraft_type when 'E195' then 25 else 20 end as min_turn,
        dayofweek(p.flight_date) as dow,
        month(p.flight_date) as month_no
    from {{ ref('gen_flight_plan') }} as p
),

weather as (
    select
        p.flight_id,
        wo.visibility_m as origin_vis_m,
        wo.gust_kt as origin_gust_kt,
        wo.present_weather as origin_wx,
        ao.atc_constrained as origin_atc,
        ad.atc_constrained as dest_atc
    from plan as p
    inner join {{ ref('airports') }} as ao on p.origin = ao.iata
    inner join {{ ref('airports') }} as ad on p.destination = ad.iata
    asof left join {{ ref('raw_weather') }} as wo
        on p.origin = wo.iata and p.sched_out_utc >= wo.observed_at
),

dest_weather as (
    select
        p.flight_id,
        wd.gust_kt as dest_gust_kt
    from plan as p
    asof left join {{ ref('raw_weather') }} as wd
        on p.destination = wd.iata and p.sched_in_utc >= wd.observed_at
),

draws as (
    -- Each cause fires with its own probability and adds an exponentially distributed delay.
    select
        p.*,
        w.origin_vis_m,
        w.origin_gust_kt,
        w.origin_atc,
        w.dest_atc,
        dw.dest_gust_kt,
        case
            when w.origin_vis_m < 800 and {{ unit_random('p.flight_id', 'wx') }} < 0.75
                then {{ exp_random('p.flight_id', 'wx_min', 40) }}
            when w.origin_gust_kt >= 35 and {{ unit_random('p.flight_id', 'wx') }} < 0.35
                then {{ exp_random('p.flight_id', 'wx_min', 20) }}
            when w.origin_wx = 'RA' and {{ unit_random('p.flight_id', 'wx') }} < 0.10
                then {{ exp_random('p.flight_id', 'wx_min', 10) }}
            else 0
        end as wx_min,
        case
            when
                {{ unit_random('p.flight_id', 'atc') }}
                < 0.03
                + 0.10 * w.origin_atc
                + case when p.month_no in (6, 7, 8) then 0.04 else 0 end
                then {{ exp_random('p.flight_id', 'atc_min', 15) }}
            else 0
        end as atc_min,
        case
            when
                {{ unit_random('p.flight_id', 'tech') }}
                < 0.02 + case when p.leg_no = 1 then 0.025 else 0 end
                then {{ exp_random('p.flight_id', 'tech_min', 40) }}
            else 0
        end as tech_min,
        case
            when {{ unit_random('p.flight_id', 'ground') }} < 0.05
                then {{ exp_random('p.flight_id', 'ground_min', 10) }}
            else 0
        end as ground_min,
        case
            when
                {{ unit_random('p.flight_id', 'pax') }}
                < 0.06 + case when p.dow in (0, 5) then 0.04 else 0 end
                then {{ exp_random('p.flight_id', 'pax_min', 7) }}
            else 0
        end as pax_min,
        case
            when {{ unit_random('p.flight_id', 'crew') }} < 0.012
                then {{ exp_random('p.flight_id', 'crew_min', 20) }}
            else 0
        end as crew_min,
        cast(6 + round(8 * w.origin_atc * {{ unit_random('p.flight_id', 'taxi_out') }}) as integer)
            as taxi_out_min,
        cast(3 + round(5 * {{ unit_random('p.flight_id', 'taxi_in') }}) as integer) as taxi_in_min,
        case
            when
                {{ unit_random('p.flight_id', 'hold') }}
                < 0.15 * w.dest_atc + case when dw.dest_gust_kt >= 35 then 0.3 else 0 end
                then cast(round({{ exp_random('p.flight_id', 'hold_min', 8) }}) as integer)
            else 0
        end as hold_min,
        cast(round({{ normal_random('p.flight_id', 'enroute', 0, 4) }}) as integer)
            as enroute_noise_min
    from plan as p
    inner join weather as w on p.flight_id = w.flight_id
    inner join dest_weather as dw on p.flight_id = dw.flight_id
),

legs as (
    select
        *,
        cast(round(wx_min + atc_min + tech_min + ground_min + pax_min + crew_min) as integer)
            as primary_min,
        case greatest(wx_min, atc_min, tech_min, ground_min, pax_min, crew_min)
            when 0 then null
            when wx_min then 'weather'
            when atc_min then 'air traffic control'
            when tech_min then 'technical'
            when ground_min then 'ground handling'
            when pax_min then 'passengers and baggage'
            else 'crew'
        end as primary_cause,
        cast(greatest(20, block_minutes - 19 + enroute_noise_min + hold_min) as integer)
            as airborne_min
    from draws
),

chain as (
    select
        flight_id,
        flight_date,
        line_id,
        leg_no,
        cancel_reason,
        min_turn,
        sched_out_min,
        0 as reactionary_min,
        case when cancel_reason is null then sched_out_min + primary_min end as out_min,
        case
            when cancel_reason is null
                then sched_out_min + primary_min + taxi_out_min + airborne_min + taxi_in_min
        end as in_min,
        -- where the aircraft is free from: carried past cancelled sectors
        case
            when cancel_reason is null
                then sched_out_min + primary_min + taxi_out_min + airborne_min + taxi_in_min
        end as last_in_min
    from legs
    where leg_no = 1

    union all

    select
        n.flight_id,
        n.flight_date,
        n.line_id,
        n.leg_no,
        n.cancel_reason,
        n.min_turn,
        n.sched_out_min,
        case
            when n.cancel_reason is null and c.last_in_min is not null
                then greatest(0, c.last_in_min + n.min_turn - n.sched_out_min)
            else 0
        end as reactionary_min,
        case
            when n.cancel_reason is null
                then
                    greatest(n.sched_out_min, coalesce(c.last_in_min + n.min_turn, 0))
                    + n.primary_min
        end as out_min,
        case
            when n.cancel_reason is null
                then
                    greatest(n.sched_out_min, coalesce(c.last_in_min + n.min_turn, 0))
                    + n.primary_min + n.taxi_out_min + n.airborne_min + n.taxi_in_min
        end as in_min,
        case
            when n.cancel_reason is null
                then
                    greatest(n.sched_out_min, coalesce(c.last_in_min + n.min_turn, 0))
                    + n.primary_min + n.taxi_out_min + n.airborne_min + n.taxi_in_min
            else c.last_in_min
        end as last_in_min
    from chain as c
    inner join legs as n
        on c.flight_date = n.flight_date and c.line_id = n.line_id and n.leg_no = c.leg_no + 1
)

select
    l.flight_id,
    l.flight_date,
    l.line_id,
    l.leg_no,
    l.tail,
    l.origin,
    l.destination,
    l.cancel_reason,
    l.primary_min,
    l.primary_cause,
    c.reactionary_min,
    l.taxi_out_min,
    l.taxi_in_min,
    l.hold_min,
    cast(l.flight_date as timestamp) + to_minutes(c.out_min) as actual_out_utc,
    cast(l.flight_date as timestamp) + to_minutes(c.out_min + l.taxi_out_min) as actual_off_utc,
    cast(l.flight_date as timestamp)
    + to_minutes(c.out_min + l.taxi_out_min + l.airborne_min) as actual_on_utc,
    cast(l.flight_date as timestamp) + to_minutes(c.in_min) as actual_in_utc
from legs as l
inner join chain as c on l.flight_id = c.flight_id

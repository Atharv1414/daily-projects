-- The day's plan: which tail flies each line of flying, and which sectors are cancelled.
-- Lines are filled from the serviceable aircraft of the right type at the line's base. With no
-- aircraft free, the whole line is cancelled: planned (21 days' notice) when a scheduled check
-- caused the shortage, short notice after an unplanned AOG. Out-and-back pairs are cancelled
-- together for gusts of 55 kt or more at an exposed airport, or crew sickness.
with lines as (
    select * from {{ ref('lines_of_flying') }}
),

line_heads as (
    select distinct
        line_id,
        base,
        aircraft_type
    from lines
),

available as (
    select
        flight_date,
        base,
        aircraft_type,
        tail,
        row_number() over (
            partition by flight_date, base, aircraft_type
            order by {{ unit_random("tail || flight_date", 'assign') }}, tail
        ) as slot
    from {{ ref('gen_aircraft_availability') }}
    where unavailable_reason is null
),

shortfall_reason as (
    select
        flight_date,
        base,
        aircraft_type,
        bool_or(unavailable_reason = 'maintenance check') as has_planned_check
    from {{ ref('gen_aircraft_availability') }}
    group by flight_date, base, aircraft_type
),

line_slots as (
    select
        c.flight_date,
        h.line_id,
        h.base,
        h.aircraft_type,
        row_number() over (
            partition by c.flight_date, h.base, h.aircraft_type order by h.line_id
        ) as slot
    from {{ ref('gen_calendar') }} as c
    cross join line_heads as h
),

assigned as (
    select
        s.flight_date,
        s.line_id,
        s.base,
        s.aircraft_type,
        a.tail,
        coalesce(r.has_planned_check, false) as has_planned_check
    from line_slots as s
    left join available as a
        on
            s.flight_date = a.flight_date
            and s.base = a.base
            and s.aircraft_type = a.aircraft_type
            and s.slot = a.slot
    left join shortfall_reason as r
        on
            s.flight_date = r.flight_date
            and s.base = r.base
            and s.aircraft_type = r.aircraft_type
),

legs as (
    select
        a.flight_date,
        a.line_id,
        a.tail,
        a.aircraft_type,
        a.has_planned_check,
        l.leg_no,
        l.flight_no,
        l.origin,
        l.destination,
        l.block_minutes,
        l.distance_km,
        (l.leg_no + 1) // 2 as pair_no,
        l.flight_no || '_' || strftime(a.flight_date, '%Y%m%d') as flight_id,
        {{ local_to_utc('a.flight_date', hhmm_to_minutes('l.sched_dep_local')) }} as sched_out_utc
    from assigned as a
    inner join lines as l on a.line_id = l.line_id
),

with_weather as (
    select
        l.*,
        l.sched_out_utc + to_minutes(l.block_minutes) as sched_in_utc,
        wo.gust_kt as origin_gust_kt,
        ao.wind_exposed as origin_exposed
    from legs as l
    inner join {{ ref('airports') }} as ao on l.origin = ao.iata
    asof left join {{ ref('raw_weather') }} as wo
        on l.origin = wo.iata and l.sched_out_utc >= wo.observed_at
),

with_dest_weather as (
    select
        w.*,
        wd.gust_kt as dest_gust_kt,
        ad.wind_exposed as dest_exposed
    from with_weather as w
    inner join {{ ref('airports') }} as ad on w.destination = ad.iata
    asof left join {{ ref('raw_weather') }} as wd
        on w.destination = wd.iata and w.sched_in_utc >= wd.observed_at
),

pairs as (
    select
        flight_date,
        line_id,
        pair_no,
        bool_or(
            (origin_gust_kt >= 55 and origin_exposed >= 0.5)
            or (dest_gust_kt >= 55 and dest_exposed >= 0.5)
        ) as weather_cancel,
        min({{ unit_random("line_id || '_' || pair_no || flight_date", 'crew_cancel') }}) < 0.004
            as crew_cancel
    from with_dest_weather
    group by flight_date, line_id, pair_no
)

select
    w.flight_id,
    w.flight_date,
    w.flight_no,
    w.line_id,
    w.leg_no,
    w.pair_no,
    w.tail,
    w.aircraft_type,
    w.origin,
    w.destination,
    w.distance_km,
    w.block_minutes,
    w.sched_out_utc,
    w.sched_in_utc,
    case
        when w.tail is null and w.has_planned_check then 'maintenance check'
        when w.tail is null then 'aircraft on ground'
        when p.weather_cancel then 'weather'
        when p.crew_cancel then 'crew sickness'
    end as cancel_reason,
    case
        when w.tail is null and w.has_planned_check then 21 * 24
        when
            w.tail is null
            then 2 + cast(floor({{ unit_random('w.flight_id', 'aog_notice') }} * 12) as integer)
        when p.weather_cancel then 3
        when
            p.crew_cancel
            then 1 + cast(floor({{ unit_random('w.flight_id', 'crew_notice') }} * 5) as integer)
    end as cancel_notice_hours
from with_dest_weather as w
inner join pairs as p
    on w.flight_date = p.flight_date and w.line_id = p.line_id and w.pair_no = p.pair_no

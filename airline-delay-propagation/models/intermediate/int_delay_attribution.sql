-- Root-cause attribution of every delayed minute (a "delay tree").
-- A root is either new departure delay on a sector (primary minutes, with the cause from its
-- delay codes), extra delay picked up in the air (holding, winds) that the next sector
-- inherits, or (rarely) delay on a sector whose inbound times are unusable. The recursion
-- follows each aircraft's day: the next sector's reactionary minutes are shared among the
-- roots in proportion to their share of this sector's arrival delay.
-- If the aircraft made up time in the air, every root shrinks by the same factor.
-- Minutes are conserved: for every sector, the attributed minutes sum to its departure delay.
with recursive sectors as (
    select
        r.flight_id,
        r.tail,
        r.flight_date,
        r.sector_seq,
        r.sched_dep_hour_local,
        r.origin,
        r.dep_delay_pos_min,
        coalesce(r.arr_delay_min, 0) as arr_delay_min,
        coalesce(r.reactionary_min, 0) as reactionary_min,
        r.primary_min,
        coalesce(c.primary_cause, 'uncoded') as primary_cause
    from {{ ref('int_rotations') }} as r
    left join {{ ref('int_coded_delays') }} as c on r.flight_id = c.flight_id
),

pairs as (
    -- each sector with the one after it on the same aircraft and day
    select
        f.flight_id,
        f.dep_delay_pos_min,
        f.arr_delay_min,
        n.flight_id as next_flight_id,
        n.reactionary_min as next_reactionary_min
    from sectors as f
    inner join sectors as n
        on f.tail = n.tail and f.flight_date = n.flight_date and n.sector_seq = f.sector_seq + 1
),

seeds as (
    select
        flight_id as root_flight_id,
        primary_cause as root_cause,
        flight_id,
        0 as hops,
        primary_min as minutes
    from sectors
    where primary_min > 0
    union all
    -- inbound ACARS times unusable: the whole delay is its own, unattributable root
    select
        flight_id as root_flight_id,
        'unattributable (bad ACARS data)' as root_cause,
        flight_id,
        0 as hops,
        dep_delay_pos_min as minutes
    from sectors
    where primary_min is null and dep_delay_pos_min > 0
    union all
    -- delay gained in the air, first felt by the next sector
    select
        flight_id as root_flight_id,
        'en-route (holding and winds)' as root_cause,
        next_flight_id as flight_id,
        1 as hops,
        next_reactionary_min * (arr_delay_min - dep_delay_pos_min) / arr_delay_min as minutes
    from pairs
    where next_reactionary_min > 0 and arr_delay_min > dep_delay_pos_min
),

walk as (
    select
        root_flight_id,
        root_cause,
        flight_id,
        hops,
        minutes
    from seeds
    union all
    select
        w.root_flight_id,
        w.root_cause,
        p.next_flight_id as flight_id,
        w.hops + 1 as hops,
        p.next_reactionary_min
        * (w.minutes * least(1.0, p.arr_delay_min / p.dep_delay_pos_min))
        / p.arr_delay_min as minutes
    from walk as w
    inner join pairs as p on w.flight_id = p.flight_id
    where
        p.next_reactionary_min > 0
        and p.dep_delay_pos_min > 0
        and p.arr_delay_min > 0
        and w.minutes > 0.001
)

select
    w.root_flight_id,
    w.root_cause,
    rs.sched_dep_hour_local as root_dep_hour_local,
    rs.origin as root_origin,
    rs.flight_date,
    w.flight_id,
    w.hops,
    w.minutes
from walk as w
inner join sectors as rs on w.root_flight_id = rs.flight_id

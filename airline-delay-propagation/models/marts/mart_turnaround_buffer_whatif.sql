-- What if scheduled turnarounds were longer? For each strategy and buffer the recursion replays
-- every aircraft's day with the same new delays (primary minutes) and the same actual block
-- times, against a stretched schedule:
--   every turn:      each turn gets the buffer, so sector k moves buffer x (k - 1) later;
--   first turn only: only the first turn of the day gets it (morning delays multiply most).
-- Knock-on delay shrinks; the cost is a longer day for every aircraft. With a 0-minute buffer
-- the replay reproduces the actual arrival times exactly (tested).
with recursive options as (
    select
        s.strategy,
        b.buffer_min
    from (select unnest({{ var('buffer_options') }}) as buffer_min) as b
    cross join (values ('every turn'), ('first turn only')) as s (strategy)
),

sectors as (
    select
        f.tail,
        f.flight_date,
        f.sector_seq,
        f.flight_id,
        a.min_turn_minutes,
        f.primary_min,
        f.actual_block_min,
        {{ minutes_between('cast(f.flight_date as timestamp)', 'f.sched_out_utc') }}
            as sched_out_min,
        {{ minutes_between('cast(f.flight_date as timestamp)', 'f.sched_in_utc') }} as sched_in_min
    from {{ ref('fct_flights') }} as f
    inner join {{ ref('stg_aircraft') }} as a on f.tail = a.tail
    where not f.is_cancelled
),

usable_days as (
    -- whole aircraft-days only: one unusable sector breaks the chain
    select
        tail,
        flight_date
    from sectors
    group by tail, flight_date
    having bool_and(actual_block_min is not null and primary_min is not null)
),

day_sectors as (
    select s.*
    from sectors as s
    inner join usable_days as u on s.tail = u.tail and s.flight_date = u.flight_date
),

replay as (
    select
        o.strategy,
        o.buffer_min,
        s.tail,
        s.flight_date,
        s.sector_seq,
        s.sched_out_min as new_sched_out_min,
        s.sched_in_min as new_sched_in_min,
        cast(0 as double) as reactionary_min,
        s.sched_out_min + s.primary_min as new_out_min,
        s.sched_out_min + s.primary_min + s.actual_block_min as new_in_min,
        0 as shift_min
    from day_sectors as s
    cross join options as o
    where s.sector_seq = 1

    union all

    select
        p.strategy,
        p.buffer_min,
        n.tail,
        n.flight_date,
        n.sector_seq,
        n.sched_out_min + {{ shift('p', 'n') }} as new_sched_out_min,
        n.sched_in_min + {{ shift('p', 'n') }} as new_sched_in_min,
        greatest(
            0, p.new_in_min + n.min_turn_minutes - (n.sched_out_min + {{ shift('p', 'n') }})
        ) as reactionary_min,
        greatest(
            n.sched_out_min + {{ shift('p', 'n') }}, p.new_in_min + n.min_turn_minutes
        ) + n.primary_min as new_out_min,
        greatest(
            n.sched_out_min + {{ shift('p', 'n') }}, p.new_in_min + n.min_turn_minutes
        ) + n.primary_min + n.actual_block_min as new_in_min,
        {{ shift('p', 'n') }} as shift_min
    from replay as p
    inner join day_sectors as n
        on p.tail = n.tail and p.flight_date = n.flight_date and n.sector_seq = p.sector_seq + 1
),

days as (
    select
        strategy,
        buffer_min,
        tail,
        flight_date,
        max(new_sched_in_min) - max(new_sched_in_min - shift_min) as added_minutes
    from replay
    group by strategy, buffer_min, tail, flight_date
),

summary as (
    select
        r.strategy,
        r.buffer_min,
        count(*) as sectors,
        round(
            100.0
            * avg(
                cast(
                    r.new_in_min - r.new_sched_in_min
                    <= {{ var('otp_threshold_minutes') }} as integer
                )
            ),
            2
        )
            as otp15_arrival_pct,
        round(avg(r.new_in_min - r.new_sched_in_min), 2) as avg_arr_delay_min,
        round(sum(r.reactionary_min), 0) as knock_on_minutes
    from replay as r
    group by r.strategy, r.buffer_min
),

cost as (
    select
        strategy,
        buffer_min,
        count(*) as aircraft_days,
        sum(added_minutes) / 60.0 as added_schedule_hours,
        count(distinct flight_date) as days_covered
    from days
    group by strategy, buffer_min
)

select
    s.strategy,
    s.buffer_min,
    s.sectors,
    s.otp15_arrival_pct,
    round(
        s.otp15_arrival_pct
        - first_value(s.otp15_arrival_pct) over (partition by s.strategy order by s.buffer_min),
        2
    )
        as otp_gain_pp,
    s.avg_arr_delay_min,
    s.knock_on_minutes,
    round(
        100.0
        * (
            1
            - s.knock_on_minutes
            / first_value(s.knock_on_minutes) over (partition by s.strategy order by s.buffer_min)
        ),
        1
    )
        as knock_on_reduction_pct,
    round(c.added_schedule_hours / c.days_covered, 1) as added_fleet_hours_per_day,
    round(c.added_schedule_hours * {{ var('schedule_hour_cost_gbp') }} / c.days_covered * 365, 0)
        as annual_cost_gbp,
    round(
        c.added_schedule_hours * {{ var('schedule_hour_cost_gbp') }} / c.days_covered * 365
        / nullif(s.otp15_arrival_pct - first_value(s.otp15_arrival_pct) over (
            partition by s.strategy order by s.buffer_min
        ), 0),
        0
    ) as annual_cost_per_otp_point_gbp
from summary as s
inner join cost as c on s.strategy = c.strategy and s.buffer_min = c.buffer_min

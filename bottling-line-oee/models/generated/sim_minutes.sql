-- The truth behind the raw feeds: what every line did in every minute. Only the generator and one
-- accuracy test read it. The models that a real plant would have see the raw_ tables only.
with shifts as (
    select
        rota.line_id,
        rota.shift_date,
        rota.shift_code,
        {{ shift_start_utc('rota.shift_date', 'shifts') }} as start_utc,
        {{ shift_end_utc('rota.shift_date', 'shifts') }} as end_utc
    from {{ ref('raw_rota') }} as rota
    inner join {{ ref('shift_patterns') }} as shifts on rota.shift_code = shifts.shift_code
),

ordered as (
    select
        shifts.*,
        last_value(orders.order_id ignore nulls) over line_so_far as order_id,
        last_value(orders.product_id ignore nulls) over line_so_far as product_id,
        orders.order_id is not null as starts_order
    from shifts
    left join {{ ref('raw_orders') }} as orders
        on
            shifts.line_id = orders.line_id
            and shifts.shift_date = orders.start_shift_date
            and shifts.shift_code = orders.start_shift_code
    window line_so_far as (
        partition by shifts.line_id order by shifts.start_utc
        rows between unbounded preceding and current row
    )
),

with_previous as (
    select
        ordered.*,
        lag(ordered.product_id)
            over (partition by ordered.line_id order by ordered.start_utc)
            as previous_product_id
    from ordered
),

planned as (
    select
        s.*,
        l.* exclude (line_id),  -- noqa: RF02
        p.format,
        p.fill_ml,
        date_diff('day', date '{{ var("start_date") }}', s.shift_date) / 7.0 as weeks_in,
        -- Changeover length: a new flavour is a rinse, a new format needs parts, and going from a
        -- strong flavour to a mild one needs a longer clean than going the other way.
        case
            when not s.starts_order then 0
            when s.previous_product_id = s.product_id then 6
            else
                l.changeover_factor * (
                    10
                    + if(was.format <> p.format, 24 + abs(was.fill_ml - p.fill_ml) / 40.0, 0)
                    + if(
                        was.flavour_rank > p.flavour_rank,
                        7 * (was.flavour_rank - p.flavour_rank),
                        0
                    )
                ) * (0.75 + 0.6 * {{ rnd('s.line_id', 's.start_utc', "'changeover'") }})
        end as changeover_minutes,
        case
            when
                {{ rnd('s.line_id', 's.start_utc', "'breakdown'") }}
                < l.breakdown_rate * (1 + l.weekly_wear * 5 * weeks_in)
                then
                    60
                    + cast(240 * {{ rnd('s.line_id', 's.start_utc', "'breakdown at'") }} as integer)
        end as breakdown_from,
        15
        + 110
        * power({{ rnd('s.line_id', 's.start_utc', "'breakdown length'") }}, 2)
            as breakdown_minutes,
        -- Where each line's breakdowns come from: line 4's conveyor is the worst of them.
        case
            when
                s.line_id = 4 and {{ rnd('s.line_id', 's.start_utc', "'cause a'") }} < 0.6
                then 'BRK_CONVEYOR'
            else
                ['BRK_FILLER', 'BRK_LABELLER', 'BRK_CONVEYOR', 'BRK_CAPPER', 'BRK_PALLETISER'][
                    1 + cast(hash(s.line_id, s.start_utc, 'cause b') % 5 as integer)
                ]
        end as breakdown_reason
    from with_previous as s
    inner join {{ ref('lines') }} as l on s.line_id = l.line_id
    inner join {{ ref('products') }} as p on s.product_id = p.product_id
    left join {{ ref('products') }} as was on s.previous_product_id = was.product_id
),

minutes as (
    select
        planned.*,
        unnest(range(date_diff('minute', planned.start_utc, planned.end_utc))) as m,
        planned.start_utc + to_minutes(m) as minute_utc,
        m // 20 as slot,
        m % 20 as slot_minute
    from planned
),

stops as (
    select
        minutes.*,
        {{ rnd('line_id', 'start_utc', 'slot', "'minor'") }} < minutes.minor_stop_rate
        and minutes.slot_minute
        >= hash(minutes.line_id, minutes.start_utc, minutes.slot, 'minor at') % 12
        and minutes.slot_minute
        < hash(minutes.line_id, minutes.start_utc, minutes.slot, 'minor at') % 12
        + 1
        + hash(minutes.line_id, minutes.start_utc, minutes.slot, 'minor length')
        % 6 as is_minor_stop,
        1
        + hash(minutes.line_id, minutes.start_utc, minutes.slot, 'minor length')
        % 6 as minor_length,
        {{ rnd('line_id', 'start_utc', 'm // 120', "'waiting'") }} < 0.09
        and minutes.m % 120 between 40 and 46
        + hash(minutes.line_id, minutes.start_utc, minutes.m // 120, 'waiting length')
        % 16 as is_waiting
    from minutes
),

states as (
    select
        stops.*,
        case
            when
                stops.m >= stops.breakdown_from
                and stops.m < stops.breakdown_from + stops.breakdown_minutes
                then stops.breakdown_reason
            when stops.m < stops.changeover_minutes then 'CHANGEOVER'
            when
                stops.shift_code = 'E'
                and isodow(stops.shift_date) = 3
                and stops.m >= 360
                and stops.m < 450
                then 'CIP'
            when stops.m >= 235 and stops.m < 265 then 'MEAL'
            when
                stops.is_waiting
                then
                    if(
                        hash(stops.line_id, stops.start_utc, stops.m // 120) % 3 = 0,
                        'NO_OPERATOR',
                        'NO_MATERIAL'
                    )
            when stops.is_minor_stop then 'JAM'
            else 'RUN'
        end as true_state,
        -- The line terminal ignores stops under three minutes. They only show up in the counter.
        if(true_state = 'JAM' and stops.minor_length < 3, 'RUN', true_state) as logged_state
    from stops
),

transitions as (
    select
        states.*,
        -- Changes happen part-way through a minute, not on the minute.
        if(
            states.m > 0 and states.true_state <> lag(states.true_state) over by_shift,
            hash(states.line_id, states.minute_utc, 'second') % 55, 0
        ) as change_second,
        coalesce(lag(states.true_state) over by_shift, states.true_state) as state_before
    from states
    window by_shift as (partition by line_id, start_utc order by m)
),

running as (
    select
        transitions.*,
        if(state_before = 'RUN', transitions.change_second, 0)
        + if(true_state = 'RUN', 60 - transitions.change_second, 0) as running_seconds,
        -- The speed the crew really held: it drifts by shift and falls each week on a worn line.
        (transitions.base_speed - transitions.weekly_wear * transitions.weeks_in)
        * (0.97 + 0.05 * {{ rnd('line_id', 'start_utc', "'speed'") }}) as speed
    from transitions
)

select
    running.line_id,
    running.shift_date,
    running.shift_code,
    running.start_utc,
    running.end_utc,
    running.m,
    running.minute_utc,
    running.order_id,
    running.product_id,
    running.true_state,
    running.logged_state,
    running.change_second,
    running.running_seconds,
    cast(round(
        commissioned.units_per_minute * running.speed * running.running_seconds / 60.0
        * (0.985 + 0.03 * {{ rnd('running.line_id', 'running.minute_utc', "'flow'") }})
    ) as integer) as units,
    cast(floor(
        units * running.reject_rate
        * if(running.starts_order and running.m < running.changeover_minutes + 20, 6.0, 1.0)
        * (0.5 + {{ rnd('running.line_id', 'running.minute_utc', "'rejects'") }})
        + {{ rnd('running.line_id', 'running.minute_utc', "'reject rounding'") }}
    ) as integer) as rejects
from running
inner join {{ ref('ideal_rate_changes') }} as commissioned
    on
        running.line_id = commissioned.line_id
        and running.format = commissioned.format
        and commissioned.effective_from = date '2025-01-01'

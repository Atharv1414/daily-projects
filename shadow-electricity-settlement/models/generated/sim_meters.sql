-- The truth about every supply: where it is, how it is connected, how much it uses and from when
-- to when it belongs to us. supply_to is the first day that is no longer ours.
with numbered as (
    select
        range as n,
        10000000 + range as meter_id,
        {{ rnd('range', "'class'") }} * 100 as class_draw,
        {{ rnd('range', "'profile'") }} as profile_draw,
        {{ rnd('range', "'use'") }} as use_draw,
        {{ rnd('range', "'move'") }} as move_draw,
        cast(floor({{ rnd('range', "'move_day'") }} * ({{ var('days') }} - 14)) as integer) + 7
            as move_day
    from range({{ var('meters') }})
),

classed as (
    select
        *,
        case
            when class_draw < 78 then 'LVD'
            when class_draw < 95 then 'LVB'
            else 'HVB'
        end as loss_class
    from numbered
)

select
    meter_id,
    loss_class,
    ['B', 'E', 'L'][1 + n % 3] as region_code,
    case
        when loss_class = 'HVB' then 'factory'
        when loss_class = 'LVB' then 'shop'
        when profile_draw < 0.62 then 'home'
        when profile_draw < 0.82 then 'electric_car'
        else 'heat_pump'
    end as profile,
    round(case loss_class
        when 'HVB' then 250000 + 650000 * use_draw
        when 'LVB' then 9000 + 50000 * use_draw * use_draw
        else 1700 + 5200 * use_draw * use_draw + if(profile_draw >= 0.62, 2600, 0)
    end) as true_annual_kwh,
    -- 7% of customers join and 6% leave during the eight weeks.
    if(move_draw < 0.07, date '{{ var("start_date") }}' + move_day, date '2024-04-01')
        as supply_from,
    if(
        move_draw between 0.07 and 0.13, date '{{ var("start_date") }}' + move_day, null
    ) as supply_to
from classed

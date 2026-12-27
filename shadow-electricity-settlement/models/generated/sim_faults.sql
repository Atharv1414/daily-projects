-- The mistakes planted in the settlement agent's records: which meter, which days, and from which
-- run on it was put right (7 = never). The models never read this table, only the tests do.
with drawn as (
    select
        *,
        {{ rnd('meter_id', "'fault'") }} as fault_draw,
        {{ rnd('meter_id', "'fault_run'") }} as run_draw,
        {{ rnd('meter_id', "'fault_day'") }} as day_draw
    from {{ ref('sim_meters') }}
),

last_day as (
    select date '{{ var("start_date") }}' + {{ var('days') }} as day_after_end
)

-- New customers who reach the agent's list late.
select
    drawn.meter_id,
    'missing' as cause_code,
    drawn.supply_from as from_date,
    least(drawn.supply_from + 5 + cast(20 * drawn.day_draw as integer), last_day.day_after_end)
        as until_date,
    [3, 4, 7][1 + cast(floor(3 * drawn.run_draw) as integer)] as fixed_in_run_order
from drawn
cross join last_day
where drawn.supply_from >= date '{{ var("start_date") }}' and drawn.fault_draw < 0.45

union all
-- Customers who left and stay on our bill.
select
    drawn.meter_id,
    'after_loss' as cause_code,
    drawn.supply_to as from_date,
    least(drawn.supply_to + 4 + cast(30 * drawn.day_draw as integer), last_day.day_after_end)
        as until_date,
    [3, 5, 7][1 + cast(floor(3 * drawn.run_draw) as integer)] as fixed_in_run_order
from drawn
cross join last_day
where drawn.supply_to is not null and drawn.fault_draw < 0.5

union all
-- High voltage customers recorded at low voltage, which has higher losses.
select
    drawn.meter_id,
    'loss_class' as cause_code,
    date '{{ var("start_date") }}' as from_date,
    last_day.day_after_end as until_date,
    7 as fixed_in_run_order
from drawn
cross join last_day
where drawn.loss_class = 'HVB' and drawn.fault_draw < 0.2

union all
-- Reads that were received in time and not loaded.
select
    drawn.meter_id,
    'estimate_used' as cause_code,
    date '{{ var("start_date") }}' + cast(30 * drawn.day_draw as integer) as from_date,
    date '{{ var("start_date") }}' + cast(30 * drawn.day_draw as integer) + 21 as until_date,
    [2, 4, 7][1 + cast(floor(3 * drawn.run_draw) as integer)] as fixed_in_run_order
from drawn
where drawn.fault_draw between 0.55 and 0.60

union all
-- Corrected files that never replaced the first version.
select
    drawn.meter_id,
    'old_read' as cause_code,
    date '{{ var("start_date") }}' as from_date,
    last_day.day_after_end as until_date,
    7 as fixed_in_run_order
from drawn
cross join last_day
where drawn.fault_draw between 0.60 and 0.85

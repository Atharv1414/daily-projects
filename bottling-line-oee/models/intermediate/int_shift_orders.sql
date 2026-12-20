-- The order and the ideal rate in force for every shift. The order comes from an ASOF join (the
-- last one started at or before the shift) and the rate from the dimension row valid on the day.
select
    shifts.shift_key,
    shifts.line_id,
    shifts.shift_date,
    shifts.shift_code,
    shifts.start_utc,
    shifts.end_utc,
    shifts.shift_seconds,
    orders.order_id,
    orders.product_id,
    orders.order_start_utc = shifts.start_utc as starts_order,
    rates.rate_key,
    rates.units_per_minute / 60.0 as ideal_units_per_second,
    original.units_per_minute / 60.0 as original_units_per_second,
    products.contribution_pence
from {{ ref('stg_shifts') }} as shifts
asof inner join {{ ref('stg_orders') }} as orders
    on
        shifts.line_id = orders.line_id
        and shifts.start_utc >= orders.order_start_utc
inner join {{ ref('products') }} as products on orders.product_id = products.product_id
inner join {{ ref('dim_ideal_rate') }} as rates
    on
        shifts.line_id = rates.line_id
        and products.format = rates.format
        and shifts.shift_date >= rates.valid_from
        and shifts.shift_date < rates.valid_to
inner join {{ ref('dim_ideal_rate') }} as original
    on
        shifts.line_id = original.line_id
        and products.format = original.format
        and original.version = 1

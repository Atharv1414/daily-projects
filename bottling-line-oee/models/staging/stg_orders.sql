select
    orders.order_id,
    orders.line_id,
    orders.product_id,
    shifts.start_utc as order_start_utc
from {{ ref('raw_orders') }} as orders
inner join {{ ref('stg_shifts') }} as shifts
    on
        orders.line_id = shifts.line_id
        and orders.start_shift_date = shifts.shift_date
        and orders.start_shift_code = shifts.shift_code

-- Production orders. A new order starts at the start of a shift, on average every second shift.
with shifts as (
    select
        line_id,
        shift_date,
        shift_code,
        row_number() over (
            partition by line_id
            order by shift_date, case shift_code when 'E' then 1 when 'L' then 2 else 3 end
        ) as shift_seq
    from {{ ref('raw_rota') }}
),

starts as (
    select *
    from shifts
    where shift_seq = 1 or {{ rnd('line_id', 'shift_seq', "'new order'") }} < 0.48
)

select
    100000 * line_id + shift_seq as order_id,
    line_id,
    shift_date as start_shift_date,
    shift_code as start_shift_code,
    cast(1 + hash(line_id, shift_seq, 'product') % 12 as integer) as product_id
from starts

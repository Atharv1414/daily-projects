-- Five bottles weighed every half hour while the line runs. Two problems are planted: line 1's
-- filler drifts low for three days from week 8, and line 5 is simply less steady than the others.
with checks as (
    select
        line_id,
        minute_utc as checked_utc,
        product_id,
        order_id,
        date_diff('day', date '{{ var("start_date") }}', shift_date) as day_no
    from {{ ref('sim_minutes') }}
    where m % 30 = 15 and true_state = 'RUN'
),

bottles as (
    select
        checks.*,
        unnest(range(1, 6)) as bottle_no
    from checks
)

select
    bottles.line_id,
    bottles.checked_utc,
    bottles.order_id,
    bottles.bottle_no,
    round(
        products.fill_ml + 2.5
        + if(bottles.line_id = 5, 2.1, 1.4)
        * {{ rnd_normal('bottles.line_id', 'bottles.checked_utc', 'bottles.bottle_no') }}
        - if(
            bottles.line_id = 1 and bottles.day_no between 50 and 52, 0.7 * (bottles.day_no - 49), 0
        ),
        2
    ) as fill_ml
from bottles
inner join {{ ref('products') }} as products on bottles.product_id = products.product_id

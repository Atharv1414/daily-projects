-- How long it takes to go from one format to another. Each line's times are divided by its own
-- median first, so that a slow line does not make a pair of formats look slow.
with orders as (
    select
        orders.line_id,
        orders.order_start_utc,
        products.format as to_format,
        lag(products.format) over (
            partition by orders.line_id order by orders.order_start_utc
        ) as from_format
    from {{ ref('stg_orders') }} as orders
    inner join {{ ref('products') }} as products on orders.product_id = products.product_id
),

changeovers as (
    select
        orders.line_id,
        orders.from_format,
        orders.to_format,
        stops.seconds / 60 as minutes,
        median(stops.seconds / 60) over (partition by orders.line_id) as line_median,
        median(stops.seconds / 60) over () as site_median
    from orders
    inner join {{ ref('fct_stop') }} as stops
        on
            orders.line_id = stops.line_id
            and orders.order_start_utc = stops.start_utc
    where
        stops.loss_category = 'Changeover'
        and orders.from_format is not null
)

select
    from_format,
    to_format,
    count(*) as changeovers,
    median(minutes) as median_minutes,
    quantile_cont(minutes, 0.9) as p90_minutes,
    median(minutes / line_median * site_median) as adjusted_minutes
from changeovers
group by from_format, to_format

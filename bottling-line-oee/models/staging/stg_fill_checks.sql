-- One row per check of five bottles, as millilitres over or under the nominal fill.
select
    checks.line_id,
    checks.checked_utc,
    count(*) as bottles,
    avg(checks.fill_ml - products.fill_ml) as mean_ml,
    max(checks.fill_ml) - min(checks.fill_ml) as range_ml
from {{ ref('raw_fill_checks') }} as checks
inner join {{ ref('raw_orders') }} as orders on checks.order_id = orders.order_id
inner join {{ ref('products') }} as products on orders.product_id = products.product_id
group by checks.line_id, checks.checked_utc

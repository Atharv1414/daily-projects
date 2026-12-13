-- The ROLLUP total must equal the sum of the line rows for every additive column.
with lines as (
    select
        sum(paid_gbp) as paid_gbp,
        sum(ibnr_gbp) as ibnr_gbp,
        sum(reserve_gbp) as reserve_gbp,
        sum(selected_ultimate_gbp) as selected_ultimate_gbp
    from {{ ref('rpt_reserve_summary') }}
    where not is_total
),

total as (
    select *
    from {{ ref('rpt_reserve_summary') }}
    where is_total
)

select
    l.reserve_gbp as lines_reserve,
    t.reserve_gbp as total_reserve
from lines as l
cross join total as t
where
    abs(l.paid_gbp - t.paid_gbp) > 0.005
    or abs(l.ibnr_gbp - t.ibnr_gbp) > 0.005
    or abs(l.reserve_gbp - t.reserve_gbp) > 0.005
    or abs(l.selected_ultimate_gbp - t.selected_ultimate_gbp) > 0.005

-- The familiar staircase: incurred (£k) for one line, origins down, development across.
-- dbt compile, then run target/compiled/.../triangle_pivot.sql in duckdb.
pivot (
    select
        accident_quarter,
        dev_q,
        round(incurred_gbp / 1000) as incurred_k
    from {{ ref('fct_triangle') }}
    where line_code = 'motor_bodily_injury' and dev_q <= 8
)
on dev_q in (1, 2, 3, 4, 5, 6, 7, 8)
using any_value(incurred_k)
order by accident_quarter

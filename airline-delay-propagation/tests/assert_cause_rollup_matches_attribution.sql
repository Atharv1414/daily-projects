-- The grand total of the ROLLUP equals the minutes in the delay tree.
with tree as (
    select round(sum(minutes), 0) as minutes
    from {{ ref('int_delay_attribution') }}
)

select
    m.delay_minutes,
    t.minutes
from {{ ref('mart_delay_causes_monthly') }} as m
cross join tree as t
where m.year_month = 'ALL' and m.root_cause = 'ALL' and m.delay_minutes <> t.minutes

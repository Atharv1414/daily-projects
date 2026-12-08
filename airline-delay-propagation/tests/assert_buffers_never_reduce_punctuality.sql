-- More buffer can only help punctuality and knock-on delay, and must cost more.
select
    strategy,
    buffer_min,
    otp15_arrival_pct,
    knock_on_minutes
from {{ ref('mart_turnaround_buffer_whatif') }}
qualify
    otp15_arrival_pct < lag(otp15_arrival_pct) over (partition by strategy order by buffer_min)
    or knock_on_minutes > lag(knock_on_minutes) over (partition by strategy order by buffer_min)
    or annual_cost_gbp < lag(annual_cost_gbp) over (partition by strategy order by buffer_min)

-- Mean time between failures and mean time to repair, from breakdowns only. MTBF uses running
-- hours, not calendar hours, so a line that is idle at weekends does not look more reliable.
with breakdowns as (
    select
        line_id,
        count(*) as breakdowns,
        sum(seconds) / 3600 as repair_hours
    from {{ ref('fct_stop') }}
    where loss_category = 'Breakdown'
    group by line_id
),

running as (
    select
        line_id,
        sum(run_seconds) / 3600 as run_hours
    from {{ ref('fct_shift_oee') }}
    group by line_id
)

select
    running.line_id,
    breakdowns.breakdowns,
    running.run_hours,
    running.run_hours / breakdowns.breakdowns as mtbf_hours,
    60 * breakdowns.repair_hours / breakdowns.breakdowns as mttr_minutes
from running
inner join breakdowns on running.line_id = breakdowns.line_id

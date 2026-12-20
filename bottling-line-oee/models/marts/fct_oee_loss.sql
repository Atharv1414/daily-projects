-- The same losses as rows: one per shift and loss, with the units and the contribution they cost.
-- Contribution is only truly lost on a line that could have sold the extra output.
with losses as (
    unpivot {{ ref('fct_shift_oee') }}
    on
    breakdown_seconds,
    changeover_seconds,
    waiting_seconds,
    minor_stop_seconds,
    uncoded_seconds,
    micro_stop_seconds,
    slow_running_seconds,
    startup_reject_seconds,
    production_reject_seconds
    into name loss_column value lost_seconds
)

select
    shift_key,
    line_id,
    shift_date,
    week_start,
    lost_seconds,
    case loss_column
        when 'breakdown_seconds' then 'Breakdowns'
        when 'changeover_seconds' then 'Changeovers'
        when 'waiting_seconds' then 'Waiting'
        when 'minor_stop_seconds' then 'Logged short stops'
        when 'uncoded_seconds' then 'Not coded'
        when 'micro_stop_seconds' then 'Micro-stops'
        when 'slow_running_seconds' then 'Slow running'
        when 'startup_reject_seconds' then 'Start-up rejects'
        when 'production_reject_seconds' then 'Production rejects'
    end as loss,
    case
        when loss_column in ('micro_stop_seconds', 'slow_running_seconds') then 'Performance'
        when loss_column in ('startup_reject_seconds', 'production_reject_seconds') then 'Quality'
        else 'Availability'
    end as oee_factor,
    lost_seconds * ideal_units_per_second as lost_units,
    lost_seconds * ideal_units_per_second * contribution_pence / 100 as lost_contribution_gbp
from losses

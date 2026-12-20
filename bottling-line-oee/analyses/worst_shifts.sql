-- The ten shifts that lost the most contribution, and what caused most of it.
select
    plant_lines.line_name,
    losses.shift_date,
    any_value(shifts.shift_code) as shift_code,
    any_value(shifts.good_seconds / shifts.planned_seconds) as oee,
    sum(losses.lost_contribution_gbp) as lost_contribution_gbp,
    arg_max(losses.loss, losses.lost_contribution_gbp) as largest_loss,
    max(losses.lost_contribution_gbp) as largest_loss_gbp
from {{ ref('fct_oee_loss') }} as losses
inner join {{ ref('fct_shift_oee') }} as shifts on losses.shift_key = shifts.shift_key
inner join {{ ref('dim_line') }} as plant_lines on losses.line_id = plant_lines.line_id
group by losses.shift_key, plant_lines.line_name, losses.shift_date
order by lost_contribution_gbp desc
limit 10

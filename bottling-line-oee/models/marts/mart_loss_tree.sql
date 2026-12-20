-- Where each line's planned time went, largest loss first, with a running share. Line 0 is the
-- site: ROLLUP adds it as the rows without a line.
with by_line as (
    select
        coalesce(line_id, 0) as line_id,
        loss,
        any_value(oee_factor) as oee_factor,
        sum(lost_seconds) / 3600 as lost_hours,
        sum(lost_units) as lost_units,
        sum(lost_contribution_gbp) as lost_contribution_gbp
    from {{ ref('fct_oee_loss') }}
    group by rollup(loss, line_id)
    having loss is not null
),

planned as (
    select
        coalesce(line_id, 0) as line_id,
        planned_hours
    from {{ ref('mart_oee_summary') }}
    where level in ('site', 'line')
)

select
    by_line.*,
    by_line.lost_hours / planned.planned_hours as oee_points,
    row_number() over largest_first as loss_rank,
    sum(by_line.lost_hours) over largest_first
    / sum(by_line.lost_hours) over (partition by by_line.line_id) as running_share
from by_line
inner join planned on by_line.line_id = planned.line_id
window largest_first as (
    partition by by_line.line_id
    order by by_line.lost_hours desc, by_line.loss asc
)

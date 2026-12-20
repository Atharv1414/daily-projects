-- Logged stops by reason. The running share answers "how many reasons make up 80% of the hours?"
with reasons as (
    select
        line_id,
        reason_name,
        loss_category,
        count(*) as stops,
        sum(seconds) / 3600 as hours,
        median(seconds) / 60 as median_minutes,
        quantile_cont(seconds, 0.9) / 60 as p90_minutes
    from {{ ref('fct_stop') }}
    where not is_planned
    group by line_id, reason_name, loss_category
)

select
    *,
    row_number() over longest_first as reason_rank,
    sum(hours) over longest_first / sum(hours) over (partition by line_id) as running_share
from reasons
window longest_first as (partition by line_id order by hours desc, reason_name asc)

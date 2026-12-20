select
    line_id,
    max(running_share) as last_share
from {{ ref('mart_downtime_pareto') }}
group by line_id
having abs(max(running_share) - 1) > 1e-9

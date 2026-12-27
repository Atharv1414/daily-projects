select
    settlement_date,
    count(*) as periods
from {{ ref('sim_periods') }}
group by settlement_date
having count(*) <> if(settlement_date = date '2025-10-26', 50, 48)

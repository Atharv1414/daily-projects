-- Every estimate or old read we complain about must be one that was planted.
select differences.*
from {{ ref('fct_difference') }} as differences
left join {{ ref('sim_faults') }} as faults
    on
        differences.meter_id = faults.meter_id
        and differences.cause_code = faults.cause_code
        and differences.settlement_date >= faults.from_date
        and differences.settlement_date < faults.until_date
where
    differences.cause_code in ('estimate_used', 'old_read')
    and faults.meter_id is null

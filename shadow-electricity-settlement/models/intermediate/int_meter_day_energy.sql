-- Metered energy for every way a meter-day can enter settlement: a row per file, and an estimate.
select
    checks.meter_id,
    checks.settlement_date,
    checks.file_id,
    list_sum(checks.readings_kwh) as kwh
from {{ ref('stg_read_checks') }} as checks
union all
select
    meter_id,
    settlement_date,
    null as file_id,
    sum(kwh) as kwh
from {{ ref('stg_estimates') }}
group by meter_id, settlement_date

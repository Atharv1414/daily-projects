-- Files that can be used for settlement.
select
    file_id,
    meter_id,
    settlement_date,
    version_no,
    received_on,
    readings_kwh
from {{ ref('stg_read_checks') }}
where reject_reason is null

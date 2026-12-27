-- One row per file and half-hour, rejected files included: the agent may have used one of them.
select
    file_id,
    generate_subscripts(readings_kwh, 1) as period_no,
    unnest(readings_kwh) as kwh
from {{ ref('stg_read_checks') }}

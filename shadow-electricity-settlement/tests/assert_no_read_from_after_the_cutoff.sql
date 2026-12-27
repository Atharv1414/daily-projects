-- Using a read that had not arrived yet would make our own calculation look better than it was.
select inputs.*
from {{ ref('int_shadow_inputs') }} as inputs
inner join {{ ref('stg_read_checks') }} as files on inputs.file_id = files.file_id
inner join {{ ref('int_run_calendar') }} as runs
    on
        inputs.settlement_date = runs.settlement_date
        and inputs.run_code = runs.run_code
where files.received_on > runs.cutoff_on or files.reject_reason is not null

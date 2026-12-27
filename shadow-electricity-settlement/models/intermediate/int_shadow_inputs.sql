{{ config(materialized='incremental', unique_key=['settlement_date', 'run_code', 'meter_id']) }}

-- Our own version of the detail report: who was our customer that day, and the newest valid read we
-- had sent by the cut-off. Inputs of a published run are frozen by its cut-off, so a run is worked
-- out once and only new runs are added.
with new_runs as (
    select *
    from {{ ref('int_run_calendar') }}
    {% if is_incremental() %}
        where run_on > (
            select coalesce(max(done.run_on), date '1900-01-01') from {{ this }} as done
        )
    {% endif %}
)

select
    runs.settlement_date,
    runs.run_code,
    runs.run_on,
    registrations.meter_id,
    registrations.region_code,
    registrations.loss_class,
    arg_max(files.file_id, files.version_no) as file_id
from new_runs as runs
inner join {{ ref('raw_registrations') }} as registrations
    on
        runs.settlement_date >= registrations.supply_from
        and (registrations.supply_to is null or runs.settlement_date < registrations.supply_to)
left join {{ ref('stg_read_files') }} as files
    on
        registrations.meter_id = files.meter_id
        and runs.settlement_date = files.settlement_date
        and runs.cutoff_on >= files.received_on
group by all

-- The settlement agent's detail report: for each run, which meters were charged to us, with which
-- loss class and which read file. No file means an estimate. The planted mistakes are applied here.
-- The agent also has a weakness of its own: it refuses what no supply at all could draw, but does
-- not ask whether a house could.
with runs as (
    select * from {{ ref('int_run_calendar') }}
),

on_the_list as (
    select
        runs.settlement_date,
        runs.run_code,
        runs.run_order,
        runs.cutoff_on,
        meters.meter_id,
        meters.loss_class
    from {{ ref('sim_meters') }} as meters
    inner join runs
        on
            meters.supply_from <= runs.settlement_date
            and (meters.supply_to is null or meters.supply_to > runs.settlement_date)
    union all
    select
        runs.settlement_date,
        runs.run_code,
        runs.run_order,
        runs.cutoff_on,
        meters.meter_id,
        meters.loss_class
    from {{ ref('sim_faults') }} as faults
    inner join {{ ref('sim_meters') }} as meters on faults.meter_id = meters.meter_id
    inner join runs
        on
            faults.from_date <= runs.settlement_date
            and faults.until_date > runs.settlement_date
            and faults.fixed_in_run_order > runs.run_order
    where faults.cause_code = 'after_loss'
),

with_mistakes as (
    select
        listed.settlement_date,
        listed.run_code,
        listed.cutoff_on,
        listed.meter_id,
        listed.loss_class,
        coalesce(bool_or(faults.cause_code = 'missing'), false) as is_missing,
        coalesce(bool_or(faults.cause_code = 'loss_class'), false) as has_wrong_class,
        coalesce(bool_or(faults.cause_code = 'estimate_used'), false) as ignores_reads,
        coalesce(bool_or(faults.cause_code = 'old_read'), false) as keeps_first_version
    from on_the_list as listed
    left join {{ ref('sim_faults') }} as faults
        on
            listed.meter_id = faults.meter_id
            and listed.settlement_date >= faults.from_date
            and listed.settlement_date < faults.until_date
            and listed.run_order < faults.fixed_in_run_order
    group by all
),

files as (
    select
        meter_id,
        settlement_date,
        file_id,
        version_no,
        min(received_on) as received_on
    from {{ ref('raw_read_files') }}
    where
        len(readings_kwh) >= 46
        and list_max(readings_kwh) <= {{ var('max_kwh_per_period') }}
    group by all
)

select
    listed.settlement_date,
    listed.run_code,
    listed.meter_id,
    if(listed.has_wrong_class, 'LVB', listed.loss_class) as loss_class,
    case
        when listed.ignores_reads then null
        when listed.keeps_first_version then arg_min(files.file_id, files.version_no)
        else arg_max(files.file_id, files.version_no)
    end as file_id
from with_mistakes as listed
left join files
    on
        listed.meter_id = files.meter_id
        and listed.settlement_date = files.settlement_date
        and listed.cutoff_on >= files.received_on
where not listed.is_missing
group by
    listed.settlement_date, listed.run_code, listed.meter_id, listed.loss_class,
    listed.has_wrong_class, listed.ignores_reads, listed.keeps_first_version

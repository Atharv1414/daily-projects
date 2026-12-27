-- Every file once, with a verdict. A file sent twice counts from the day it first arrived.
with files as (
    select
        file_id,
        meter_id,
        settlement_date,
        version_no,
        min(received_on) as received_on,
        count(*) as times_received,
        any_value(readings_kwh) as readings_kwh
    from {{ ref('raw_read_files') }}
    group by file_id, meter_id, settlement_date, version_no
),

days as (
    select
        settlement_date,
        count(*) as periods
    from {{ ref('sim_periods') }}
    group by settlement_date
)

select
    files.*,
    case
        when len(files.readings_kwh) <> days.periods then 'wrong number of half-hours'
        when list_min(files.readings_kwh) < 0 then 'negative use'
        when
            list_max(files.readings_kwh) > {{ var('max_kwh_per_period') }}
            then 'more than any supply can draw'
        when
            list_sum(files.readings_kwh)
            > 100 * registrations.assumed_annual_kwh / 365 then 'a hundred times the usual use'
    end as reject_reason
from files
inner join days on files.settlement_date = days.settlement_date
inner join
    {{ ref('raw_registrations') }} as registrations
    on files.meter_id = registrations.meter_id

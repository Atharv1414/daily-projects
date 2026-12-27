-- One file per meter and day, with a list of half-hourly values. Most arrive the next day. Some
-- are late, a few never come, some are corrected, some are sent twice, some are in the wrong unit.
with days as (
    select
        meter_id,
        settlement_date,
        list(kwh order by period_no) as readings_kwh,
        {{ rnd('meter_id', "'comms'") }} as comms_draw,
        {{ rnd('meter_id', 'settlement_date', "'late'") }} as late_draw,
        {{ rnd('meter_id', 'settlement_date', "'how_late'") }} as how_late_draw,
        {{ rnd('meter_id', 'settlement_date', "'error'") }} as error_draw,
        {{ rnd('meter_id', 'settlement_date', "'repeat'") }} as repeat_draw
    from {{ ref('sim_half_hours') }}
    group by meter_id, settlement_date
),

arrivals as (
    select
        *,
        -- One meter in ten sits in a cellar with a poor signal.
        settlement_date + cast(case
            when late_draw >= if(comms_draw < 0.1, 0.55, 0.05) then 1
            else 2 + floor(330 * pow(how_late_draw, 2.6))
        end as integer) as first_received_on
    from days
    where late_draw >= if(comms_draw < 0.1, 0.03, 0.001)
),

versions as (
    -- As first sent. 1 in 100 files is wrong: too high by half, or in Wh instead of kWh.
    select
        meter_id,
        settlement_date,
        1 as version_no,
        first_received_on as received_on,
        case
            when error_draw < 0.0015 then list_transform(readings_kwh, lambda kwh: kwh * 1000)
            when
                error_draw < 0.010
                then list_transform(readings_kwh, lambda kwh: round(kwh * 1.5, 4))
            when error_draw < 0.012 then readings_kwh[1:40]
            else readings_kwh
        end as readings_kwh
    from arrivals
    union all
    select
        meter_id,
        settlement_date,
        2 as version_no,
        first_received_on + 3 + cast(floor(60 * how_late_draw) as integer) as received_on,
        readings_kwh
    from arrivals
    where error_draw < 0.012
),

sent_again as (
    select * from versions
    union all
    select
        versions.meter_id,
        versions.settlement_date,
        versions.version_no,
        versions.received_on + 1 as received_on,
        versions.readings_kwh
    from versions
    inner join arrivals
        on
            versions.meter_id = arrivals.meter_id
            and versions.settlement_date = arrivals.settlement_date
    where arrivals.repeat_draw < 0.01
)

select
    cast(meter_id as varchar)
    || '-'
    || strftime(settlement_date, '%Y%m%d')
    || '-v'
    || cast(version_no as varchar)
        as file_id,
    meter_id,
    settlement_date,
    version_no,
    received_on,
    readings_kwh
from sent_again

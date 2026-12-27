-- For the three mistakes that always change the bill, found and planted meter-days must be the same
-- set. Rows are meter-days in one and not in the other.
with planted as (
    select
        runs.settlement_date,
        runs.run_code,
        faults.meter_id,
        faults.cause_code
    from {{ ref('sim_faults') }} as faults
    inner join {{ ref('int_run_calendar') }} as runs
        on
            faults.from_date <= runs.settlement_date
            and faults.until_date > runs.settlement_date
            and faults.fixed_in_run_order > runs.run_order
    inner join {{ ref('sim_meters') }} as meters on faults.meter_id = meters.meter_id
    where
        faults.cause_code in ('missing', 'after_loss')
        or (
            faults.cause_code = 'loss_class'
            and runs.settlement_date >= meters.supply_from
            and (meters.supply_to is null or runs.settlement_date < meters.supply_to)
        )
),

found as (
    select
        settlement_date,
        run_code,
        meter_id,
        cause_code
    from {{ ref('fct_difference') }}
    where cause_code in ('missing', 'after_loss', 'loss_class')
)

(
    select * from planted
    except
    select * from found
)
union all
(
    select * from found
    except
    select * from planted
)

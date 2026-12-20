-- The counters wrap, restart, lose readings and arrive late. After all that, each line's derived
-- output must be within 0.1% of what the generator made. Also catches an incremental table that was
-- not rebuilt after the source changed.
with truth as (
    select
        line_id,
        sum(units) as units,
        sum(rejects) as rejects
    from {{ ref('sim_minutes') }}
    group by line_id
),

derived as (
    select
        line_id,
        sum(units) as units,
        sum(rejects) as rejects
    from {{ ref('fct_shift_oee') }}
    group by line_id
)

select
    truth.line_id,
    truth.units,
    derived.units as derived_units
from truth
left join derived on truth.line_id = derived.line_id
where
    derived.units is null
    or abs(derived.units - truth.units) > 0.001 * truth.units
    or abs(derived.rejects - truth.rejects) > 0.001 * truth.rejects

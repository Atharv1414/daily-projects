-- Did a line get better, or did its target get easier? Compares the four weeks before and after a
-- change of ideal rate, measured with the rate in force and then with the original rate throughout.
with changes as (
    select distinct
        line_id,
        valid_from as changed_on
    from {{ ref('dim_ideal_rate') }}
    where version > 1
),

periods as (
    select
        fct.line_id,
        changes.changed_on,
        if(fct.shift_date < changes.changed_on, 'before', 'after') as period,
        sum(fct.good_seconds) / sum(fct.planned_seconds) as reported_oee,
        sum(fct.good_seconds * fct.ideal_units_per_second / fct.original_units_per_second)
        / sum(fct.planned_seconds) as like_for_like_oee
    from {{ ref('fct_shift_oee') }} as fct
    inner join changes on fct.line_id = changes.line_id
    where fct.shift_date between changes.changed_on - 28 and changes.changed_on + 27
    group by all
),

side_by_side as (
    select
        line_id,
        changed_on,
        max(reported_oee) filter (where period = 'before') as reported_before,
        max(reported_oee) filter (where period = 'after') as reported_after,
        max(like_for_like_oee) filter (where period = 'before') as like_for_like_before,
        max(like_for_like_oee) filter (where period = 'after') as like_for_like_after
    from periods
    group by line_id, changed_on
)

select
    *,
    reported_after - reported_before as reported_change,
    like_for_like_after - like_for_like_before as real_change,
    reported_change - real_change as change_from_the_standard
from side_by_side

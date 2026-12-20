-- OEE at every level the dashboard can ask for, in one pass. CUBE makes all eight
-- combinations and HAVING keeps five of them (GROUPING SETS would say it directly, but SQLFluff
-- cannot read it yet). Each level is formed from summed seconds, so none is an average of another.
select
    case grouping_id(fct.line_id, fct.week_start, fct.shift_code)
        when 7 then 'site'
        when 3 then 'line'
        when 5 then 'week'
        when 6 then 'shift'
        when 1 then 'line and week'
    end as level,
    fct.line_id,
    fct.week_start,
    fct.shift_code,
    count(*) as shifts,
    sum(fct.units) as units,
    sum(fct.planned_seconds) / 3600 as planned_hours,
    {{ availability() }} as availability,
    {{ performance() }} as performance,
    {{ quality() }} as quality,
    {{ oee() }} as oee
from {{ ref('fct_shift_oee') }} as fct
group by cube(fct.line_id, fct.week_start, fct.shift_code)
having grouping_id(fct.line_id, fct.week_start, fct.shift_code) in (1, 3, 5, 6, 7)

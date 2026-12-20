-- The lines, the weeks and the shifts must each add up to the site.
with totals as (
    select
        level,
        sum(units) as units,
        sum(planned_hours) as planned_hours
    from {{ ref('mart_oee_summary') }}
    group by level
)

select
    totals.level,
    totals.units,
    site.units as site_units
from totals
inner join totals as site on site.level = 'site'
where
    totals.units <> site.units
    or abs(totals.planned_hours - site.planned_hours) > 0.001

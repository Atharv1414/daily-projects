-- Do the delay codes tell the truth? Compares duty managers' codes with the knock-on delay
-- measured from ACARS times. Bad coding hides where delay really starts.
with late as (
    select
        f.flight_id,
        d.year_month,
        f.dep_delay_min,
        f.reactionary_min,
        f.primary_min,
        coalesce(c.codes_entered, 0) as codes_entered,
        coalesce(c.coded_minutes, 0) as coded_minutes,
        coalesce(c.coded_reactionary_minutes, 0) as coded_reactionary_minutes,
        coalesce(c.coded_misc_minutes, 0) as coded_misc_minutes
    from {{ ref('fct_flights') }} as f
    inner join {{ ref('dim_date') }} as d on f.flight_date = d.date_day
    left join {{ ref('int_coded_delays') }} as c on f.flight_id = c.flight_id
    where f.dep_delay_min >= 3 and f.decomposition_status <> 'inbound times unusable'
)

select
    coalesce(year_month, 'ALL') as year_month,
    count(*) as late_departures,
    round(100.0 * avg(cast(codes_entered > 0 as integer)), 1) as coded_pct,
    round(sum(reactionary_min), 0) as measured_knock_on_minutes,
    round(sum(coded_reactionary_minutes), 0) as coded_93_minutes,
    round(100.0 * sum(coded_reactionary_minutes) / nullif(sum(reactionary_min), 0), 1)
        as knock_on_coded_as_93_pct,
    count(*) filter (
        where reactionary_min >= 5 and coded_reactionary_minutes = 0 and codes_entered > 0
    )
        as knock_on_miscoded_flights,
    round(sum(coded_misc_minutes), 0) as coded_99_minutes,
    count(*) filter (where codes_entered > 0 and abs(coded_minutes - dep_delay_min) >= 2)
        as minutes_mismatch_flights
from late
group by rollup(year_month)

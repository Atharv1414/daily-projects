-- Overcharges and undercharges by cause and run. They are kept apart: a net figure would hide both.
select
    runs.run_code,
    runs.run_order,
    coalesce(causes.cause_name, 'All causes') as cause_name,
    count(distinct differences.meter_id) as meters,
    count(*) as meter_days,
    sum(greatest(differences.overcharged_gbp, 0)) as overcharged_gbp,
    sum(least(differences.overcharged_gbp, 0)) as undercharged_gbp,
    sum(differences.overcharged_gbp) as net_gbp
from {{ ref('fct_difference') }} as differences
inner join {{ ref('causes') }} as causes on differences.cause_code = causes.cause_code
inner join {{ ref('settlement_runs') }} as runs on differences.run_code = runs.run_code
group by runs.run_code, runs.run_order, rollup(causes.cause_name)

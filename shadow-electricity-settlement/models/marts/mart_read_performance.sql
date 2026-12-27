-- Share of energy settled on real reads, by run: what the reads we sent allow, and what was used.
with energy as (
    select
        inputs.settlement_date,
        inputs.run_code,
        inputs.meter_id,
        inputs.region_code,
        inputs.file_id is not null as is_actual,
        ours.kwh
    from {{ ref('int_shadow_inputs') }} as inputs
    inner join {{ ref('int_meter_day_energy') }} as ours
        on
            inputs.meter_id = ours.meter_id
            and inputs.settlement_date = ours.settlement_date
            and inputs.file_id is not distinct from ours.file_id
),

agent as (
    select
        detail.run_code,
        {{ actual_share('used.kwh', 'detail.file_id is not null') }} as agent_actual_share
    from {{ ref('raw_settlement_detail') }} as detail
    inner join {{ ref('int_meter_day_energy') }} as used
        on
            detail.meter_id = used.meter_id
            and detail.settlement_date = used.settlement_date
            and detail.file_id is not distinct from used.file_id
    group by detail.run_code
)

select
    runs.run_order,
    runs.run_code,
    count(distinct energy.settlement_date) as days,
    {{ actual_share('energy.kwh', 'energy.is_actual') }} as our_actual_share,
    any_value(agent.agent_actual_share) as agent_actual_share,
    any_value(runs.actual_energy_target_pct) / 100.0 as target_share,
    {{ actual_share('energy.kwh', 'energy.is_actual') }}
    >= any_value(runs.actual_energy_target_pct) / 100.0 as meets_target
from energy
inner join {{ ref('settlement_runs') }} as runs on energy.run_code = runs.run_code
inner join agent on energy.run_code = agent.run_code
group by runs.run_order, runs.run_code

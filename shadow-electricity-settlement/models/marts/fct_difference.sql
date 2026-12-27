-- Each disagreement split into causes that add up exactly. Order of the steps:
--   1. should the meter be on the bill at all?
--   2. right amount of energy? (at our loss factor)
--   3. right loss factor? (on the energy that was charged)
-- A meter-day can have both an energy and a loss cause. Positive numbers mean we were overcharged.
with steps as (
    select
        settlement_date,
        run_code,
        meter_id,
        case
            when not is_ours then 'after_loss'
            when not is_charged then 'missing'
            -- Both on an estimate, or both on one read: only the loss class can differ.
            when coalesce(our_file_id, '') = coalesce(charged_file_id, '') then null
            when charged_file_id is null then 'estimate_used'
            when our_file_id is null then 'faulty_read'
            else 'old_read'
        end as energy_cause,
        sum((charged_kwh - our_kwh) * our_mwh_per_kwh) as energy_mwh,
        sum((charged_kwh - our_kwh) * our_mwh_per_kwh * system_price_gbp_per_mwh) as energy_gbp,
        sum(charged_kwh * (charged_mwh_per_kwh - our_mwh_per_kwh)) as loss_mwh,
        sum(charged_kwh * (charged_mwh_per_kwh - our_mwh_per_kwh) * system_price_gbp_per_mwh)
            as loss_gbp
    from {{ ref('int_difference_periods') }}
    group by all
),

classified as (
    select
        steps.*,
        -- If the file they used is one we refused, the read itself is impossible.
        if(checks.reject_reason is not null, 'faulty_read', steps.energy_cause) as cause_code
    from steps
    left join {{ ref('int_detail_differences') }} as differences
        on
            steps.settlement_date = differences.settlement_date
            and steps.run_code = differences.run_code
            and steps.meter_id = differences.meter_id
    left join {{ ref('stg_read_checks') }} as checks
        on
            differences.charged_file_id = checks.file_id
            and differences.is_ours
)

select
    settlement_date,
    run_code,
    meter_id,
    cause_code,
    energy_mwh as overcharged_mwh,
    energy_gbp as overcharged_gbp
from classified
where cause_code is not null
union all
select
    settlement_date,
    run_code,
    meter_id,
    'loss_class' as cause_code,
    loss_mwh as overcharged_mwh,
    loss_gbp as overcharged_gbp
from classified
where loss_mwh <> 0

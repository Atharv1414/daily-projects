-- Meter-days where the agent's detail report and ours disagree, with both versions side by side.
select
    coalesce(ours.settlement_date, theirs.settlement_date) as settlement_date,
    coalesce(ours.run_code, theirs.run_code) as run_code,
    coalesce(ours.meter_id, theirs.meter_id) as meter_id,
    ours.meter_id is not null as is_ours,
    theirs.meter_id is not null as is_charged,
    ours.loss_class as our_loss_class,
    theirs.loss_class as charged_loss_class,
    ours.file_id as our_file_id,
    theirs.file_id as charged_file_id
from {{ ref('int_shadow_inputs') }} as ours
full outer join {{ ref('raw_settlement_detail') }} as theirs
    on
        ours.settlement_date = theirs.settlement_date
        and ours.run_code = theirs.run_code
        and ours.meter_id = theirs.meter_id
where
    ours.meter_id is null
    or theirs.meter_id is null
    or ours.loss_class <> theirs.loss_class
    or ours.file_id is distinct from theirs.file_id

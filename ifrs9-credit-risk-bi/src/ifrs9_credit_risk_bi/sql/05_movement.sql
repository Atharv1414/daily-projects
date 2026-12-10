-- Why did the allowance change? Opening to closing, account by account, with no balancing figure.
--
-- For an account that was there in both months the inputs are switched from last month's to this
-- month's one group at a time, and each step is the change that group caused:
--   exposure -> stage -> grade -> model version -> economic scenarios -> overlay
-- A new model can itself move an account to stage 2. So the stage step uses the stage the account
-- would have had on the old model, and the rest of the transfer belongs to the model step.
-- The order is a convention (see docs/ARCHITECTURE.md); the total does not depend on it.

create or replace table fct_ecl_movement as
with opening as (
    -- Last month's rows, dated to the month in which they are the opening position.
    select f.* exclude (month_end), d.month_end
    from fct_account_month as f
    inner join dim_month as d on f.month_end = d.previous_month_end
),

closing as (
    select f.*
    from fct_account_month as f
    inner join dim_month as d using (month_end)
    where d.previous_month_end is not null
),

pairs as (
    select
        stage_of(n.stage = 3, n.days_past_due, gm.pd_12m, origin.pd_12m) as stage_on_old_model,
        coalesce(n.account_id, o.account_id) as account_id,
        coalesce(n.month_end, o.month_end) as month_end,
        coalesce(n.brand, o.brand) as brand,
        coalesce(n.product, o.product) as product,
        o.stage as opening_stage,
        n.stage as closing_stage,
        coalesce(o.total_ecl, 0) as opening_ecl,
        coalesce(n.total_ecl, 0) as closing_ecl,
        o.modelled_ecl as old_modelled,
        n.modelled_ecl as new_modelled,
        coalesce(n.overlay_ecl, 0) - coalesce(o.overlay_ecl, 0) as overlay_change,
        ecl(
            o.stage, n.balance, n.undrawn, o.pd_12m, o.lgd, n.life_years, n.interest_rate,
            os.scenarios
        ) as after_exposure,
        ecl(
            stage_on_old_model, n.balance, n.undrawn, o.pd_12m, o.lgd, n.life_years, n.interest_rate,
            os.scenarios
        ) as after_stage,
        ecl(
            stage_on_old_model, n.balance, n.undrawn, gm.pd_12m, gm.lgd, n.life_years, n.interest_rate,
            os.scenarios
        ) as after_grade,
        ecl(
            n.stage, n.balance, n.undrawn, n.pd_12m, n.lgd, n.life_years, n.interest_rate,
            os.scenarios
        ) as after_model
    from closing as n
    full outer join opening as o
        on n.account_id = o.account_id and n.month_end = o.month_end
    left join dim_scenario_set as os on o.scenario_set = os.scenario_set
    -- Today's grade on last month's model.
    left join dim_model as gm
        on n.product = gm.product and n.grade = gm.grade and o.model_version = gm.model_version
    left join dim_account as a on n.account_id = a.account_id
    left join dim_model as origin
        on
            a.product = origin.product and a.origination_grade = origin.grade
            and o.model_version = origin.model_version
)

select
    p.account_id,
    p.month_end,
    p.brand,
    p.product,
    p.opening_stage,
    p.closing_stage,
    p.stage_on_old_model,
    p.opening_ecl,
    case when p.old_modelled is null then p.closing_ecl else 0 end as new_lending,
    case
        when p.new_modelled is null and e.event_type is distinct from 'WRITE_OFF'
            then -p.opening_ecl
        else 0
    end as repaid,
    case when p.new_modelled is null and e.event_type = 'WRITE_OFF' then -p.opening_ecl else 0 end
        as written_off,
    coalesce(p.after_exposure - p.old_modelled, 0) as exposure,
    coalesce(p.after_stage - p.after_exposure, 0) as stage_transfer,
    coalesce(p.after_grade - p.after_stage, 0) as risk_grade,
    coalesce(p.after_model - p.after_grade, 0) as model_change,
    coalesce(
        case when p.old_modelled is not null then p.new_modelled - p.after_model end, 0
    ) as economic_scenarios,
    case
        when p.old_modelled is not null and p.new_modelled is not null then p.overlay_change
        else 0
    end as overlay,
    p.closing_ecl,
    case when e.event_type = 'WRITE_OFF' then e.amount::double else 0 end as balance_written_off
from pairs as p
left join stg_event as e on p.account_id = e.account_id and p.month_end = e.event_month;

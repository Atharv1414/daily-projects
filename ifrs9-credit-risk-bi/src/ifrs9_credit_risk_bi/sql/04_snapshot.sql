-- Periodic snapshot: one row per open account per month end, staged and measured.

create or replace table int_risk as
select
    l.*,
    a.brand,
    a.product,
    a.interest_rate,
    a.opened_month,
    coalesce(a.behavioural_life, greatest(a.term_months - l.months_on_book, 1) / 12.0)
        as life_years,
    drawable(l.balance, l.credit_limit, a.credit_conversion) as undrawn,
    m.model_version,
    m.pd_12m,
    m.lgd,
    origin.pd_12m as origination_pd,
    s.scenario_set,
    s.scenarios,
    -- In default now, or within the last three month ends: the probation period before an
    -- account may leave stage 3.
    max(case when l.days_past_due >= 90 then 1 else 0 end) over (
        partition by l.account_id order by l.month_end rows between 3 preceding and current row
    ) = 1 as in_default_or_probation
from stg_ledger as l
inner join dim_account as a using (account_id)
inner join dim_model as m
    on
        a.product = m.product and l.grade = m.grade
        and l.month_end >= m.valid_from and l.month_end < m.valid_to
-- Origination risk is measured with the model in force today, so that a recalibration does not
-- look like a deterioration of every customer. A few can still cross the one-point threshold.
inner join dim_model as origin
    on
        a.product = origin.product and a.origination_grade = origin.grade
        and m.model_version = origin.model_version
inner join dim_scenario_set as s
    on l.month_end >= s.valid_from and l.month_end < s.valid_to;

create or replace table int_staged as
select
    *,
    stage_of(in_default_or_probation, days_past_due, pd_12m, origination_pd) as stage,
    case
        when days_past_due >= 90 then 'In default: 90 days past due'
        when in_default_or_probation then 'Probation after default'
        when days_past_due >= 30 then '30 days past due'
        when risk_has_risen(pd_12m, origination_pd)
            then 'Risk grade much worse than at origination'
        else 'Performing'
    end as stage_reason
from int_risk;

create or replace table fct_account_month as
with measured as (
    select
        *,
        ecl(stage, balance, undrawn, pd_12m, lgd, life_years, interest_rate, scenarios)
            as modelled_ecl,
        weighted_pd(pd_12m, scenarios) as reported_pd
    from int_staged
)

select
    m.account_id,
    m.month_end,
    m.brand,
    m.product,
    m.stage,
    m.stage_reason,
    m.grade,
    m.days_past_due,
    m.months_on_book,
    m.balance,
    m.undrawn,
    m.life_years,
    m.interest_rate,
    m.pd_12m,
    m.lgd,
    m.reported_pd,
    m.model_version,
    m.scenario_set,
    m.modelled_ecl,
    m.modelled_ecl * coalesce(o.uplift, 0) as overlay_ecl,
    m.modelled_ecl * (1 + coalesce(o.uplift, 0)) as total_ecl
from measured as m
left join dim_overlay as o
    on m.product = o.product and m.month_end between o.from_month and o.to_month;

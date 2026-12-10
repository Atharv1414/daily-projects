-- Marts: small tables at the grain of the dashboard. All keep brand and product, because
-- row-level security filters on them.

create or replace table mart_position as
select
    month_end,
    brand,
    product,
    stage,
    count(*) as accounts,
    sum(balance)::double as balance,
    sum(modelled_ecl) as modelled_ecl,
    sum(overlay_ecl) as overlay_ecl,
    sum(total_ecl) as total_ecl,
    count(*) filter (where days_past_due >= 30) as accounts_30dpd,
    coalesce(sum(balance) filter (where days_past_due >= 30), 0)::double as balance_30dpd
from fct_account_month
group by all;

create or replace table mart_movement as
select
    month_end,
    brand,
    product,
    sum(opening_ecl) as opening_ecl,
    sum(new_lending) as new_lending,
    sum(repaid) as repaid,
    sum(exposure) as exposure,
    sum(stage_transfer) as stage_transfer,
    sum(risk_grade) as risk_grade,
    sum(model_change) as model_change,
    sum(economic_scenarios) as economic_scenarios,
    sum(overlay) as overlay,
    sum(written_off) as written_off,
    sum(closing_ecl) as closing_ecl,
    sum(balance_written_off) as balance_written_off,
    -- What the income statement bears: the change in the allowance plus the loans written off.
    sum(closing_ecl) - sum(opening_ecl) + sum(balance_written_off) as impairment_charge
from fct_ecl_movement
group by all;

-- Where did each stage go in a month? 'New' and the two ways out complete the rows.
create or replace table mart_migration as
select
    m.month_end,
    m.brand,
    m.product,
    coalesce('Stage ' || m.opening_stage, 'New') as from_state,
    case
        when m.closing_stage is not null then 'Stage ' || m.closing_stage
        when m.balance_written_off > 0 then 'Written off'
        else 'Repaid'
    end as to_state,
    count(*) as accounts,
    sum(coalesce(o.balance, n.balance))::double as balance
from fct_ecl_movement as m
inner join dim_month as d using (month_end)
left join fct_account_month as o
    on m.account_id = o.account_id and d.previous_month_end = o.month_end
left join fct_account_month as n
    on m.account_id = n.account_id and m.month_end = n.month_end
group by all;

-- Vintages: share of each quarter's new lending that has ever defaulted, by months on book.
-- Only lending made inside the window is used: for older loans, early defaults were never seen.
create or replace table mart_vintage as
with lent as (
    select a.account_id, a.brand, a.product, a.cohort, a.opened_month
    from dim_account as a
    where a.opened_month > (select min(month_end) from dim_month)
),

first_default as (
    select account_id, min(months_on_book) as default_mob
    from fct_account_month
    where days_past_due >= 90
    group by account_id
),

cohort as (
    select
        brand,
        product,
        cohort,
        count(*) as lent_accounts,
        -- Stop where the youngest loan of the cohort stops, or the curve would bend down.
        datediff('month', max(max(opened_month)) over (partition by cohort),
            (select max(month_end) from dim_month)) as last_mob
    from lent
    group by brand, product, cohort
)

select
    c.brand,
    c.product,
    c.cohort,
    mob.months_on_book,
    c.lent_accounts,
    count(f.account_id) as defaulted_accounts
from cohort as c
cross join lateral (
    select unnest(range(0, c.last_mob + 1)) as months_on_book
) as mob
inner join lent as l
    on c.brand = l.brand and c.product = l.product and c.cohort = l.cohort
left join first_default as f
    on l.account_id = f.account_id and f.default_mob <= mob.months_on_book
group by all;

-- Calibration: what the model predicted for performing accounts, and what they did in the next
-- twelve months. Accounts that leave without defaulting count as good.
create or replace table mart_calibration as
with observation as (
    select month_end
    from dim_month
    where month_no in (
        (select max(month_no) - 12 from dim_month), (select max(month_no) - 24 from dim_month)
    )
)

select
    f.month_end as observed_at,
    f.model_version,
    f.brand,
    f.product,
    f.grade,
    count(*) as accounts,
    sum(f.reported_pd) as predicted_defaults,
    sum(f.pd_12m) as model_defaults,
    count(*) filter (
        where exists (
            select 1
            from fct_account_month as later
            where
                later.account_id = f.account_id
                and later.days_past_due >= 90
                and later.month_end > f.month_end
                and later.month_end <= f.month_end + interval 12 month + interval 3 day
        )
    ) as actual_defaults
from fct_account_month as f
inner join observation as o using (month_end)
where f.stage < 3
group by all;

-- Control: the risk ledger against finance's general ledger, with documented differences.
create or replace table mart_gl_reconciliation as
select
    g.month_end::date as month_end,
    g.brand,
    g.product,
    g.gl_balance::double as gl_balance,
    coalesce(p.balance, 0) as risk_balance,
    coalesce(r.amount, 0)::double as explained,
    g.gl_balance::double - coalesce(p.balance, 0) - coalesce(r.amount, 0)::double as unexplained,
    r.explanation
from raw_general_ledger as g
left join (
    select month_end, brand, product, sum(balance) as balance
    from mart_position
    group by all
) as p on g.month_end::date = p.month_end and g.brand = p.brand and g.product = p.product
left join raw_reconciling_items as r
    on g.month_end = r.month_end and g.brand = r.brand and g.product = r.product;

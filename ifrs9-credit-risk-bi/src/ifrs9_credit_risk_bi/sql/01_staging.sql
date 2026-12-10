-- Staging: one clean row per account and month, and a quarantine for everything refused.
create or replace table stg_account as
select
    account_id,
    upper(trim(brand)) as brand,
    product,
    region,
    opened_month::date as opened_month,
    term_months::integer as term_months,
    original_balance::decimal(18, 2) as original_balance,
    interest_rate::double as interest_rate,
    origination_grade::integer as origination_grade
from raw_accounts;

create or replace table stg_ledger_checked as
select
    l.account_id,
    l.month_end::date as month_end,
    l.balance::decimal(18, 2) as balance,
    l.credit_limit::decimal(18, 2) as credit_limit,
    -- The core system leaves the field blank for some accounts that are up to date.
    coalesce(l.days_past_due, 0)::integer as days_past_due,
    l.grade::integer as grade,
    l.months_on_book::integer as months_on_book,
    l.load_seq::integer as load_seq,
    case
        when a.account_id is null then 'account not in the master'
        when l.balance < 0 then 'negative balance'
        when l.grade not between 1 and 8 then 'grade out of range'
    end as refused_because
from raw_ledger as l
left join stg_account as a using (account_id);

create or replace table quarantine_ledger as
select * from stg_ledger_checked where refused_because is not null;

-- The latest load wins; exact re-sends collapse to one row.
create or replace table stg_ledger as
select * exclude (refused_because, load_seq)
from stg_ledger_checked
where refused_because is null
qualify row_number() over (partition by account_id, month_end order by load_seq desc) = 1;

create or replace table stg_event as
select distinct
    account_id,
    event_month::date as event_month,
    event_type,
    amount::decimal(18, 2) as amount
from raw_events;

-- Dimensions, and the model parameters turned into validity intervals.
create or replace table dim_month as
select
    month_end,
    row_number() over (order by month_end) as month_no,
    lag(month_end) over (order by month_end) as previous_month_end,
    strftime(month_end, '%b %Y') as month_name,
    year(month_end) as year_no,
    quarter(month_end) as quarter_no
from (select distinct month_end from stg_ledger);

create or replace table dim_product as
select * from (
    values
    ('MTG', 'Mortgage', 'Secured', 0.00, null),
    ('PLN', 'Personal loan', 'Unsecured', 0.00, null),
    ('CRD', 'Credit card', 'Unsecured', 0.45, 3.0),
    ('MOT', 'Motor finance', 'Secured', 0.00, null),
    ('SME', 'SME term loan', 'Business', 0.00, null)
) as t (product, product_name, product_group, credit_conversion, behavioural_life);

create or replace table dim_brand as
select * from (
    values ('PEN', 'Pennard Bank'), ('TID', 'Tidewell Direct'), ('COR', 'Corran Business')
) as t (brand, brand_name);

create or replace table dim_account as
select
    a.*,
    p.product_name,
    p.product_group,
    p.credit_conversion,
    p.behavioural_life,
    b.brand_name,
    year(a.opened_month) || ' Q' || quarter(a.opened_month) as cohort
from stg_account as a
inner join dim_product as p using (product)
inner join dim_brand as b using (brand);

-- A model version is in force until the next one starts.
create or replace table dim_model as
select
    model_version,
    product,
    grade,
    pd_12m::double as pd_12m,
    lgd::double as lgd,
    effective_from::date as valid_from,
    coalesce(
        lead(effective_from::date) over (partition by product, grade order by effective_from),
        date '9999-12-31'
    ) as valid_to
from raw_model_parameters;

-- One row per scenario set, scenarios side by side, so that a set is one join and one argument.
create or replace table dim_scenario_set as
with packed as (
    select
        scenario_set,
        min(effective_from)::date as valid_from,
        list(
            {'w': weight::double, 'pd_x': pd_mult::double, 'lgd_x': lgd_mult::double}
            order by scenario
        ) as scenarios
    from raw_scenarios
    group by scenario_set
)

select
    scenario_set,
    scenarios,
    valid_from,
    coalesce(lead(valid_from) over (order by valid_from), date '9999-12-31') as valid_to
from packed;

create or replace table dim_overlay as
select
    product,
    from_month::date as from_month,
    to_month::date as to_month,
    uplift::double as uplift,
    reason
from raw_overlays;

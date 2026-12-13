-- How long claims take to be reported, by line and overall (ROLLUP adds the all-lines row),
-- as at the current valuation. Long reporting delays are why bodily injury carries most of the
-- IBNR. Only claims reported by the valuation date are visible, so recent accident quarters
-- understate the tail.
select
    coalesce(line_code, 'all_lines') as line_code,
    grouping(line_code) = 1 as is_total,
    count(*) as reported_claims,
    quantile_cont(report_lag_days, 0.5) as median_lag_days,
    quantile_cont(report_lag_days, 0.9) as p90_lag_days,
    quantile_cont(report_lag_days, 0.99) as p99_lag_days,
    avg(case when report_lag_days <= 30 then 1.0 else 0.0 end) as share_within_30_days,
    avg(case when report_lag_days <= 365 then 1.0 else 0.0 end) as share_within_a_year,
    count(*) filter (where is_catastrophe) as catastrophe_claims
from {{ ref('stg_claims') }}
where report_date <= cast('{{ var("valuation_date") }}' as date)
group by rollup(line_code)

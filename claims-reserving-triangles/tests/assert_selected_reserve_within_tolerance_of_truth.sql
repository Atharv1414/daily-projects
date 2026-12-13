-- Regression guard on the whole method: across all lines, the selected ultimate must be within
-- 5% of the simulated truth. A change that breaks the triangles usually breaks this first.
select
    sum(estimate_gbp) as estimate_gbp,
    sum(true_ultimate_gbp) as true_ultimate_gbp
from {{ ref('fct_hindsight') }}
where method = 'selected'
having abs(sum(estimate_gbp) / sum(true_ultimate_gbp) - 1) > 0.05

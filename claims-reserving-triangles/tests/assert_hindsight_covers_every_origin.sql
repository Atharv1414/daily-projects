-- Six methods for every line and accident quarter of the current valuation.
select
    line_code,
    accident_q,
    count(*) as n_methods
from {{ ref('fct_hindsight') }}
group by line_code, accident_q
having count(*) <> 6

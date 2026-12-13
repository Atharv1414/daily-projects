-- Origins share estimated factors, so the covariance term can only add to the error.
select *
from {{ ref('fct_mack_line') }}
where mack_se_gbp < se_if_independent_gbp - 0.01

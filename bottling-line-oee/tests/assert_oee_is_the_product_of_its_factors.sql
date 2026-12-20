select *
from {{ ref('mart_oee_summary') }}
where abs(oee - availability * performance * quality) > 1e-9

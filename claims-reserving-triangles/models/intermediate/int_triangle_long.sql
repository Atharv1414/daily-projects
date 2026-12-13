-- The triangles unpivoted to one row per measure (paid, incurred) so that factor selection,
-- projection and Mack are written once and run for both.
select
    valuation,
    valuation_q,
    line_code,
    accident_q,
    dev_q,
    calendar_q,
    is_latest_diagonal,
    measure,
    value_pence / 100.0 as value_gbp
from {{ ref('int_triangle_cells') }}
unpivot (value_pence for measure in (paid_pence as paid, incurred_pence as incurred))

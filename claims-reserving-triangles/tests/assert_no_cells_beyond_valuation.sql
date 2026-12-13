-- A triangle cell must never sit in the future of its own valuation.
select *
from {{ ref('int_triangle_cells') }}
where calendar_q > valuation_q

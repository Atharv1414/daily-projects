select rota.*
from {{ ref('raw_rota') }} as rota
left join {{ ref('fct_shift_oee') }} as shifts
    on
        rota.line_id = shifts.line_id
        and rota.shift_date = shifts.shift_date
        and rota.shift_code = shifts.shift_code
where shifts.shift_key is null

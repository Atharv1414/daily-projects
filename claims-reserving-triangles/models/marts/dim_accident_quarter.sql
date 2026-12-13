select
    range as accident_q,
    {{ quarter_label('range') }} as accident_quarter,
    2021 + range // 4 as accident_year,
    cast(date '2021-01-01' + to_months(cast(range * 3 as integer)) as date) as quarter_start,
    cast(
        date '2021-01-01' + to_months(cast(range * 3 + 3 as integer)) - interval 1 day as date
    ) as quarter_end
from range(0, {{ valuation_quarter() }} + 1)

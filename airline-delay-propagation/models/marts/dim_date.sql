select
    flight_date as date_day,
    year(flight_date) as year_no,
    month(flight_date) as month_no,
    strftime(flight_date, '%Y-%m') as year_month,
    'Q' || quarter(flight_date) || ' ' || year(flight_date) as quarter_label,
    dayname(flight_date) as day_name,
    isodow(flight_date) as iso_dow,
    case
        when month(flight_date) in (12, 1, 2) then 'winter'
        when month(flight_date) in (3, 4, 5) then 'spring'
        when month(flight_date) in (6, 7, 8) then 'summer'
        else 'autumn'
    end as season,
    {{ is_bst('flight_date') }} as is_bst
from {{ ref('gen_calendar') }}

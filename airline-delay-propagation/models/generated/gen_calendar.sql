-- One row per operating day. Volume is controlled by the `days` var.
select
    cast(cast('{{ var("start_date") }}' as date) + to_days(cast(range as integer)) as date)
        as flight_date
from range({{ var("days") }})

-- Which shifts each line was staffed for. Lines 1 to 3 run every day, lines 4 to 6 on weekdays.
with days as (
    select date '{{ var("start_date") }}' + cast(range as integer) as shift_date
    from range({{ var('days') }})
)

select
    plant_lines.line_id,
    days.shift_date,
    shifts.shift_code
from {{ ref('lines') }} as plant_lines
cross join days
cross join {{ ref('shift_patterns') }} as shifts
where
    plant_lines.runs_weekends
    or isodow(days.shift_date) <= 5

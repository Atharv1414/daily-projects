-- For every shift: planned time less good time equals the nine losses, to a thousandth of a second.
select
    shifts.shift_key,
    shifts.planned_seconds - shifts.good_seconds as unexplained_before,
    sum(losses.lost_seconds) as explained
from {{ ref('fct_shift_oee') }} as shifts
inner join {{ ref('fct_oee_loss') }} as losses on shifts.shift_key = losses.shift_key
group by shifts.shift_key, shifts.planned_seconds, shifts.good_seconds
having
    abs(shifts.planned_seconds - shifts.good_seconds - sum(losses.lost_seconds)) > 0.001
    or count(*) <> 9

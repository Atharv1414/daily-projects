-- The split of departure delay into knock-on and new minutes is rebuilt from messy ACARS
-- feeds. Wherever the times are usable it must equal the generator's ground truth exactly.
select
    r.flight_id,
    r.reactionary_min,
    g.reactionary_min as true_reactionary_min,
    r.primary_min,
    g.primary_min as true_primary_min
from {{ ref('int_rotations') }} as r
inner join {{ ref('gen_flight_actuals') }} as g on r.flight_id = g.flight_id
where
    r.decomposition_status <> 'inbound times unusable'
    and (
        abs(r.reactionary_min - g.reactionary_min) > 0.001
        or abs(r.primary_min - g.primary_min) > 0.001
    )

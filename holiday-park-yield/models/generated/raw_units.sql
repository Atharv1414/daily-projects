-- Pitches and holiday homes. A park's capacity is what every occupancy and yield figure is
-- divided by, so the inventory is modelled per unit rather than as a single number per park.
with grades as (
    select * from (
        values
        ('LODGE', 'Hot tub lodge', 6, 1),
        ('CARAVAN', 'Static caravan', 6, 2),
        ('POD', 'Glamping pod', 4, 3),
        ('TOURING', 'Touring pitch', 5, 4)
    ) as g (unit_grade, grade_name, sleeps, grade_rank)
),

counts as (
    select * from (
        values
        (1, 'LODGE', 24), (1, 'CARAVAN', 96), (1, 'POD', 18), (1, 'TOURING', 60),
        (2, 'LODGE', 14), (2, 'CARAVAN', 52), (2, 'POD', 22), (2, 'TOURING', 44),
        (3, 'LODGE', 18), (3, 'CARAVAN', 120), (3, 'POD', 12), (3, 'TOURING', 80),
        (4, 'LODGE', 20), (4, 'CARAVAN', 40), (4, 'POD', 26), (4, 'TOURING', 30)
    ) as c (park_id, unit_grade, unit_count)
),

expanded as (
    select
        counts.park_id,
        counts.unit_grade,
        numbered.unit_number,
        counts.park_id * 10000 + numbered.unit_number as unit_id_seed
    from counts
    cross join unnest(generate_series(1, counts.unit_count)) as numbered (unit_number)
)

select
    expanded.park_id * 10000 + grades.grade_rank * 1000 + expanded.unit_number as unit_id,
    expanded.park_id,
    expanded.unit_grade,
    grades.grade_name,
    grades.sleeps,
    expanded.unit_number,
    -- A tenth of the holiday homes are owner-occupied and never let.
    case
        when expanded.unit_grade not in ('LODGE', 'CARAVAN') then true
        when {{ rnd('expanded.unit_id_seed', 'owner') }} % 10 = 0 then false
        else true
    end as is_lettable
from expanded
inner join grades on expanded.unit_grade = grades.unit_grade

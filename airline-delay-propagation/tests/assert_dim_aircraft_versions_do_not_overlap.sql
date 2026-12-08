-- Type 2 dimension: a tail's versions must tile time with no gaps or overlaps, with exactly
-- one current version.
select
    tail,
    valid_from,
    valid_to
from {{ ref('dim_aircraft') }}
qualify
    lead(valid_from) over (partition by tail order by valid_from) <> valid_to + 1
    or sum(cast(is_current as integer)) over (partition by tail) <> 1

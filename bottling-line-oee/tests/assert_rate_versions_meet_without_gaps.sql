select *
from (
    select
        *,
        lead(valid_from) over (partition by line_id, format order by valid_from) as next_valid_from
    from {{ ref('dim_ideal_rate') }}
)
where
    valid_from >= valid_to
    or (next_valid_from is not null and next_valid_from <> valid_to)

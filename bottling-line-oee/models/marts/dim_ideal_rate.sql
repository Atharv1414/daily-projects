-- Slowly changing dimension, type 2: one row per version of a rate, with the dates it was valid.
select
    line_id,
    format,
    units_per_minute,
    note,
    effective_from as valid_from,
    row_number() over by_rate as version,
    format('{}-{}-v{}', line_id, format, version) as rate_key,
    lead(effective_from, 1, date '9999-12-31') over by_rate as valid_to,
    valid_to = date '9999-12-31' as is_current
from {{ ref('ideal_rate_changes') }}
window by_rate as (partition by line_id, format order by effective_from)

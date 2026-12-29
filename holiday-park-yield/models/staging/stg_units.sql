select
    unit_id,
    park_id,
    unit_grade,
    grade_name,
    sleeps,
    is_lettable,
    unit_number
from {{ ref('raw_units') }}

select
    club_id,
    club_name,
    short_name,
    ground,
    capacity
from {{ ref('stg_clubs') }}

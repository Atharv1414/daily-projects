select
    club_id,
    manager_name,
    cast(appointed_on as date) as appointed_on,
    departure_reason
from {{ ref('manager_appointments') }}

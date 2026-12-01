-- Slowly changing dimension (type 2) of club managers built from the appointment log: each
-- spell gets valid_from / valid_to dates and an is_current flag.
with appointments as (
    select * from {{ ref('stg_manager_appointments') }}
)

select
    club_id * 1000 + row_number() over (partition by club_id order by appointed_on)
        as manager_spell_id,
    club_id,
    manager_name,
    appointed_on as valid_from,
    lead(appointed_on) over (partition by club_id order by appointed_on) - 1 as valid_to,
    lead(appointed_on) over (partition by club_id order by appointed_on) is null as is_current,
    departure_reason
from appointments

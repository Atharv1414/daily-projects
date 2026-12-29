-- Every version must end exactly where the next begins. A gap would mean a window of time when
-- the booking had no state at all, and the pace snapshots would miss it.
select
    current_version.booking_ref,
    current_version.version_number,
    current_version.valid_to,
    next_version.valid_from
from {{ ref('int_booking_versions') }} as current_version
inner join {{ ref('int_booking_versions') }} as next_version
    on
        current_version.booking_ref = next_version.booking_ref
        and current_version.version_number + 1 = next_version.version_number
where current_version.valid_to <> next_version.valid_from

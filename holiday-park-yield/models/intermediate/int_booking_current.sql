-- Where the booking ended up: one row per booking, as it stands today.
select
    booking_ref,
    booked_on,
    park_id,
    unit_grade,
    arrival_date,
    departure_date,
    nights,
    adults,
    children,
    party_size,
    channel,
    promo_code,
    total_price_gbp,
    booking_lead_days,
    version_number as versions,
    event_type = 'CANCELLED' as is_cancelled,
    version_number > 1 and event_type <> 'CANCELLED' as was_amended,
    case
        when extract(month from arrival_date) >= 2 then extract(year from arrival_date)
        else extract(year from arrival_date) - 1
    end as season_year
from {{ ref('int_booking_versions') }}
where is_current

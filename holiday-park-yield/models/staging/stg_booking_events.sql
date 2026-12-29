-- The booking event log, cleaned: duplicates dropped, channel tidied, money in pounds.
--
-- De-duplication is on the event id with `qualify`, not `distinct`: two deliveries of the same
-- event are identical today, but a re-send that differs in one column must not silently become
-- two events, and the row_number tells us how many arrived.
with ordered as (
    select
        event_id,
        booking_ref,
        event_type,
        event_at,
        cast(event_at as date) as event_on,
        park_id,
        unit_grade,
        arrival_date,
        nights,
        adults,
        children,
        adults + children as party_size,
        coalesce(nullif(upper(trim(channel)), ''), 'UNKNOWN') as channel,
        promo_code,
        total_price_pence,
        {{ pence_to_pounds('total_price_pence') }} as total_price_gbp,
        arrival_date + nights as departure_date,
        date_diff('day', cast(event_at as date), arrival_date) as lead_days,
        count(*) over (partition by event_id) as deliveries
    from {{ ref('raw_booking_events') }}
    qualify row_number() over (partition by event_id order by event_at) = 1
)

select
    *,
    -- A booking taken after the guests were due to arrive is not a booking the business made;
    -- it is a correction keyed to the wrong date, and it must not reach the revenue marts.
    lead_days >= 0 and nights between 1 and 28 as is_plausible
from ordered

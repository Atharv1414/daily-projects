-- Every version of every booking, with the window of time it was the truth.
--
-- This is the slowly-changing dimension the source system does not keep. Each event begins a
-- version that stands until the next event for that booking, so the history is gap-free and
-- "what did the books look like on 1 May?" becomes a single predicate on the validity window.
with events as (
    select *
    from {{ ref('stg_booking_events') }}
    where is_plausible
),

versioned as (
    select
        booking_ref,
        event_id,
        event_type,
        event_at as valid_from,
        -- Ordering by event_at then event_id: amendments can arrive before the creation they
        -- amend, and the id breaks the tie in the order the source system issued them.
        lead(event_at) over (
            partition by booking_ref order by event_at, event_id
        ) as next_event_at,
        row_number() over (partition by booking_ref order by event_at, event_id) as version_number,
        first_value(event_type) over (
            partition by booking_ref order by event_at, event_id
        ) as first_event_type,
        min(cast(event_at as date)) over (partition by booking_ref) as booked_on,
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
        lead_days
    from events
)

select
    booking_ref,
    event_id,
    event_type,
    version_number,
    first_event_type,
    booked_on,
    valid_from,
    coalesce(next_event_at, timestamp '2099-12-31 00:00:00') as valid_to,
    next_event_at is null as is_current,
    event_type <> 'CANCELLED' as is_on_the_books,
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
    date_diff('day', booked_on, arrival_date) as booking_lead_days
from versioned

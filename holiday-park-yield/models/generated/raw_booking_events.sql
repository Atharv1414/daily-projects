-- The booking system's event log: one row every time a booking is taken, amended or cancelled.
--
-- This is the only record of what was sold. There is no table of "current bookings" anywhere in
-- the raw layer, because the real system does not have one either: the reservations platform
-- publishes events, and anything the business wants to know — including what the books looked
-- like eleven weeks before a bank holiday weekend — has to be reconstructed from them.
--
-- The log is deliberately awkward in the ways a real feed is: events are re-sent, the channel
-- arrives in mixed case and is sometimes missing, and an amendment can arrive before the
-- creation it amends.
{{ config(materialized='table') }}

-- Demand is drawn against the inventory itself: each booking picks a lettable unit at random, so
-- every park and grade gets trade in proportion to what it has to sell. Weighting parks by hand
-- looked right in the totals and left the twelve glamping pods at Saltmere Sands three times
-- oversold while the touring field stood empty.
with inventory as (
    select
        row_number() over (order by unit_id) as pick_id,
        park_id,
        unit_grade
    from {{ ref('raw_units') }}
    where is_lettable
),

numbers as (
    select
        range as n,
        1
        + cast({{ rnd('range', 'unit') }} % (select count(*) from inventory) as integer) as pick_id
    from range(1, {{ var('booking_count') }} + 1)
),

-- When people arrive is drawn from the shape of the season rather than from a bell curve about
-- midsummer. Each open night carries a weight — the season band, trebled on the Saturday
-- changeover — and a booking is placed by drawing a point on the cumulative weight and finding
-- the night it lands in. Clamping a normal draw into the season instead piled a year's worth of
-- stranded demand on to the opening and closing weekends, which showed up as 90% occupancy in
-- the quietest weeks of the year.
arrival_weights as (
    select
        parks.park_id,
        season.season_year,
        nights.stay_date,
        case nights.season_band
            when 'PEAK' then 80.0
            when 'HIGH' then 70.0
            when 'MID' then 46.0
            else 22.0
        end
        * case when nights.day_of_week = 6 then 3.0 else 1.0 end as weight
    from {{ ref('raw_parks') }} as parks
    cross join unnest([2025, 2026]) as season (season_year)
    inner join {{ ref('raw_season_weeks') }} as nights
        on
            nights.stay_date >= parks.season_opens_on
            - case when season.season_year = 2025 then 364 else 0 end
            and nights.stay_date <= parks.season_closes_on
            - case when season.season_year = 2025 then 364 else 0 end
            - 15
),

arrival_cdf as (
    select
        park_id,
        season_year,
        stay_date,
        sum(weight) over (
            partition by park_id, season_year order by stay_date
        ) - weight as weight_from,
        sum(weight) over (partition by park_id, season_year order by stay_date) as weight_to,
        sum(weight) over (partition by park_id, season_year) as weight_total
    from arrival_weights
),

draws as (
    select
        numbers.n,
        inventory.park_id,
        inventory.unit_grade,
        case when {{ rnd('numbers.n', 'season') }} % 2 = 0 then 2025 else 2026 end as season_year,
        cast({{ rnd('numbers.n', 'arrive') }} % 1000000 as double) / 1000000.0 as arrival_draw
    from numbers
    inner join inventory on numbers.pick_id = inventory.pick_id
),

bookings as (
    select
        draws.n as booking_number,
        'WB' || lpad(cast(100000 + draws.n as varchar), 7, '0') as booking_ref,
        draws.park_id,
        draws.unit_grade,
        draws.season_year,
        arrival_cdf.stay_date as first_arrival_date,
        case
            when {{ rnd('draws.n', 'nights') }} % 100 < 44 then 7
            when {{ rnd('draws.n', 'nights') }} % 100 < 62 then 3
            when {{ rnd('draws.n', 'nights') }} % 100 < 76 then 4
            when {{ rnd('draws.n', 'nights') }} % 100 < 86 then 2
            when {{ rnd('draws.n', 'nights') }} % 100 < 94 then 10
            else 14
        end as first_nights,
        2 + cast({{ rnd('draws.n', 'adults') }} % 3 as integer) as adults,
        cast({{ rnd('draws.n', 'children') }} % 4 as integer) as children,
        -- How far ahead the booking was taken. Most of the book is sold inside twenty weeks.
        cast(
            pow(cast({{ rnd('draws.n', 'lead') }} % 1000000 as double) / 1000000.0, 2.2) * 330
            as integer
        ) as lead_days,
        case
            when {{ rnd('draws.n', 'channel') }} % 100 < 58 then 'WEB'
            when {{ rnd('draws.n', 'channel') }} % 100 < 76 then 'web'  -- the same, shouting less
            when {{ rnd('draws.n', 'channel') }} % 100 < 88 then 'PHONE'
            -- the feed sometimes omits it
            when {{ rnd('draws.n', 'channel') }} % 100 < 97 then 'OTA'
        end as channel,
        case
            when {{ rnd('draws.n', 'promo') }} % 100 < 8 then 'EARLYBIRD'
            when {{ rnd('draws.n', 'promo') }} % 100 < 14 then 'LATEDEAL'
            when {{ rnd('draws.n', 'promo') }} % 100 < 18 then 'STAFF'
        end as promo_code
    from draws
    inner join arrival_cdf
        on
            draws.park_id = arrival_cdf.park_id
            and draws.season_year = arrival_cdf.season_year
            and draws.arrival_draw * arrival_cdf.weight_total >= arrival_cdf.weight_from
            and draws.arrival_draw * arrival_cdf.weight_total < arrival_cdf.weight_to
),

with_dates as (
    select
        *,
        first_arrival_date - cast(lead_days as integer) as created_on,
        -- A fifth of bookings are amended at least once: an extra night or two, or a change of
        -- party. A tenth are cancelled, mostly close to arrival.
        {{ rnd('booking_number', 'amend') }} % 100 < 20 as is_amended,
        {{ rnd('booking_number', 'cancel') }} % 100 < 11 as is_cancelled,
        1 + cast({{ rnd('booking_number', 'extra') }} % 3 as integer) as extra_nights
    from bookings
),

-- Both the booked stay and the amended stay are priced from the rate card in force on the day
-- the booking was taken, night by night.
variants as (
    select
        with_dates.booking_number,
        variant.variant_id,
        with_dates.park_id,
        with_dates.unit_grade,
        with_dates.first_arrival_date,
        with_dates.created_on,
        with_dates.first_nights
        + case when variant.variant_id = 1 then with_dates.extra_nights else 0 end as nights
    from with_dates
    cross join (select unnest([0, 1]) as variant_id) as variant
    where variant.variant_id = 0 or with_dates.is_amended
),

priced as (
    select
        variants.booking_number,
        variants.variant_id,
        sum(cards.nightly_rate_pence) as list_price_pence
    from variants
    inner join {{ ref('raw_season_weeks') }} as season
        on
            variants.first_arrival_date <= season.stay_date
            and season.stay_date < variants.first_arrival_date + variants.nights
    inner join {{ ref('raw_rate_cards') }} as cards
        on
            variants.park_id = cards.park_id
            and variants.unit_grade = cards.unit_grade
            and season.season_band = cards.season_band
            and variants.created_on between cards.valid_from and cards.valid_to
    group by variants.booking_number, variants.variant_id
),

discounted as (
    select
        with_dates.*,
        priced.variant_id,
        priced.list_price_pence,
        case with_dates.promo_code
            when 'EARLYBIRD' then 0.12
            when 'LATEDEAL' then 0.20
            when 'STAFF' then 0.35
            else 0.0
        end
        -- Long stays and quiet weeks get discretionary money off at the desk as well.
        + case
            when with_dates.first_nights >= 10 then 0.05
            when with_dates.lead_days < 7 then 0.08
            else 0.0
        end as discount_rate
    from with_dates
    inner join priced on with_dates.booking_number = priced.booking_number
),

created_events as (
    select
        booking_number * 10 + 1 as event_id,
        booking_ref,
        'CREATED' as event_type,
        cast(created_on as timestamp)
        + cast({{ rnd('booking_number', 'hour') }} % 57600 + 25200 as integer) * interval 1 second
            as event_at,
        park_id,
        unit_grade,
        first_arrival_date as arrival_date,
        first_nights as nights,
        adults,
        children,
        channel,
        promo_code,
        cast(round(list_price_pence * (1 - discount_rate)) as integer) as total_price_pence
    from discounted
    where variant_id = 0
),

amended_events as (
    select
        booking_number * 10 + 2 as event_id,
        booking_ref,
        'AMENDED' as event_type,
        cast(created_on as timestamp)
        + cast(
            1 + {{ rnd('booking_number', 'amendday') }} % greatest(lead_days, 2) as integer
        ) * interval 1 day
        + cast({{ rnd('booking_number', 'amendhour') }} % 57600 + 25200 as integer)
        * interval 1 second
            as event_at,
        park_id,
        unit_grade,
        first_arrival_date as arrival_date,
        first_nights + extra_nights as nights,
        adults,
        children
        + case when {{ rnd('booking_number', 'party') }} % 2 = 0 then 1 else 0 end as children,
        channel,
        promo_code,
        cast(round(list_price_pence * (1 - discount_rate)) as integer) as total_price_pence
    from discounted
    where variant_id = 1
),

cancelled_events as (
    select
        booking_number * 10 + 3 as event_id,
        booking_ref,
        'CANCELLED' as event_type,
        cast(
            first_arrival_date - cast(
                {{ rnd('booking_number', 'cancelday') }}
                % greatest(least(lead_days, 120), 1) as integer
            ) as timestamp
        )
        + cast({{ rnd('booking_number', 'cancelhour') }} % 57600 + 25200 as integer)
        * interval 1 second
            as event_at,
        park_id,
        unit_grade,
        first_arrival_date as arrival_date,
        first_nights as nights,
        adults,
        children,
        channel,
        promo_code,
        0 as total_price_pence
    from discounted
    where variant_id = 0 and is_cancelled
),

everything as (
    select * from created_events
    union all
    select * from amended_events
    union all
    select * from cancelled_events
),

-- One event in fifty is delivered twice, byte for byte. Anything that counts bookings has to
-- cope with that, which is why staging de-duplicates on the event id.
resent as (
    select * from everything
    where {{ rnd('event_id', 'resend') }} % 50 = 0
)

select
    event_id,
    booking_ref,
    event_type,
    event_at,
    park_id,
    unit_grade,
    arrival_date,
    nights,
    adults,
    children,
    channel,
    promo_code,
    total_price_pence,
    'RESERVATIONS' as source_system
from everything
union all
select
    event_id,
    booking_ref,
    event_type,
    event_at,
    park_id,
    unit_grade,
    arrival_date,
    nights,
    adults,
    children,
    channel,
    promo_code,
    total_price_pence,
    'RESERVATIONS' as source_system
from resent

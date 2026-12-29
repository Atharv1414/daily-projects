-- One row per night sold, priced at the rate card that was in force when the booking was taken.
--
-- The money is spread across the nights in proportion to each night's list price, so a week that
-- straddles the end of the school holidays carries its discount where it was really given. The
-- rate card join is point-in-time on the booking date, not the stay date: a guest who booked in
-- August 2025 holds the old card even though they arrive after the repricing.
with stays as (
    select *
    from {{ ref('int_booking_current') }}
    where not is_cancelled
),

nights as (
    select
        stays.booking_ref,
        stays.park_id,
        stays.unit_grade,
        stays.channel,
        stays.promo_code,
        stays.season_year,
        stays.booked_on,
        stays.arrival_date,
        stays.nights,
        stays.party_size,
        stays.total_price_gbp,
        stays.booking_lead_days,
        calendar.stay_date,
        calendar.season_band,
        calendar.trading_week_start,
        calendar.is_weekend,
        calendar.is_school_holiday,
        cards.nightly_rate_gbp as list_rate_gbp,
        cards.rate_card_version,
        row_number() over (
            partition by stays.booking_ref order by calendar.stay_date
        ) as night_number
    from stays
    inner join {{ ref('stg_season_nights') }} as calendar
        on
            stays.arrival_date <= calendar.stay_date
            and stays.departure_date > calendar.stay_date
    inner join {{ ref('stg_rate_cards') }} as cards
        on
            stays.park_id = cards.park_id
            and stays.unit_grade = cards.unit_grade
            and calendar.season_band = cards.season_band
            and stays.booked_on between cards.valid_from and cards.valid_to
)

select
    *,
    sum(list_rate_gbp) over (partition by booking_ref) as booking_list_gbp,
    round(
        total_price_gbp * list_rate_gbp
        / nullif(sum(list_rate_gbp) over (partition by booking_ref), 0),
        2
    ) as night_revenue_gbp
from nights

-- One row per booking as it stands, with what it is worth and how it was sold.
with booking_list_values as (
    select
        booking_ref,
        max(booking_list_gbp) as list_gbp
    from {{ ref('int_booking_nights') }}
    group by booking_ref
),

bookings as (
    select
        live.*,
        calendar.trading_week_start as stay_week_start,
        calendar.season_band as arrival_season_band,
        calendar.is_school_holiday as arrives_in_school_holiday,
        booking_list_values.list_gbp
    from {{ ref('int_booking_current') }} as live
    inner join {{ ref('dim_date') }} as calendar
        on live.arrival_date = calendar.stay_date
    left join booking_list_values
        on live.booking_ref = booking_list_values.booking_ref
)

select
    booking_ref,
    park_id,
    unit_grade,
    season_year,
    booked_on,
    arrival_date,
    departure_date,
    stay_week_start,
    arrival_season_band,
    arrives_in_school_holiday,
    nights,
    adults,
    children,
    party_size,
    channel,
    coalesce(promo_code, 'NONE') as promo_code,
    promo_code is not null as has_promo,
    booking_lead_days,
    versions,
    was_amended,
    is_cancelled,
    total_price_gbp,
    list_gbp,
    case when is_cancelled then 0 else total_price_gbp end as realised_gbp,
    round(total_price_gbp / nullif(nights, 0), 2) as nightly_gbp,
    round(
        100.0 * (list_gbp - total_price_gbp) / nullif(list_gbp, 0), 1
    ) as discount_pct,
    least(cast(floor(booking_lead_days / 7) as integer), 26) as lead_weeks
from bookings

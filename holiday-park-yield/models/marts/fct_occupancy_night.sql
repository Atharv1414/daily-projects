-- Park, grade and night: what there was to sell, what sold, and what it earned.
--
-- The group sells by grade rather than by unit, and at peak it knowingly takes more bookings for
-- a grade than it has units of it, moving guests up on arrival. Occupancy is therefore capped at
-- capacity and the overhang is reported beside it rather than hidden inside a figure over 100%.
with sold as (
    select
        park_id,
        unit_grade,
        stay_date,
        count(*) as nights_sold,
        sum(night_revenue_gbp) as revenue_gbp,
        sum(list_rate_gbp) as list_gbp,
        sum(party_size) as guests
    from {{ ref('int_booking_nights') }}
    group by park_id, unit_grade, stay_date
)

select
    available.park_id,
    available.unit_grade,
    available.stay_date,
    available.trading_week_start,
    available.season_band,
    available.season_year,
    available.is_weekend,
    available.is_school_holiday,
    available.units_available,
    coalesce(sold.nights_sold, 0) as nights_sold,
    least(coalesce(sold.nights_sold, 0), available.units_available) as units_occupied,
    greatest(coalesce(sold.nights_sold, 0) - available.units_available, 0) as units_overbooked,
    coalesce(sold.revenue_gbp, 0) as revenue_gbp,
    coalesce(sold.list_gbp, 0) as list_gbp,
    coalesce(sold.guests, 0) as guests,
    round(
        100.0 * least(coalesce(sold.nights_sold, 0), available.units_available)
        / available.units_available, 2
    ) as occupancy_pct,
    -- Average daily rate: revenue per night sold. Revenue per available night (RevPAN) is the
    -- one that cannot be gamed by selling fewer nights at a higher price.
    round(coalesce(sold.revenue_gbp, 0) / nullif(sold.nights_sold, 0), 2) as adr_gbp,
    round(coalesce(sold.revenue_gbp, 0) / available.units_available, 2) as revpan_gbp,
    coalesce(sold.nights_sold, 0) >= available.units_available as is_full
from {{ ref('int_unit_nights') }} as available
left join sold
    on
        available.park_id = sold.park_id
        and available.unit_grade = sold.unit_grade
        and available.stay_date = sold.stay_date

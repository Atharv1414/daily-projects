-- The money spread across the nights has to add back up to what the guest is paying, to the
-- penny allowed for rounding each night. This is the reconciliation that lets a revenue figure
-- taken from the night grain be quoted beside one taken from the booking grain.
with per_booking as (
    select
        nights.booking_ref,
        sum(nights.night_revenue_gbp) as allocated_gbp,
        max(nights.total_price_gbp) as booking_gbp,
        count(*) as nights_counted
    from {{ ref('int_booking_nights') }} as nights
    group by nights.booking_ref
)

select *
from per_booking
where abs(allocated_gbp - booking_gbp) > 0.01 * nights_counted

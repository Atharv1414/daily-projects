-- When bookings fall over, and what they were worth. A cancellation ten weeks out is a week that
-- can be sold again; one taken four days out is a lost week, so the curve is what justifies
-- holding back inventory or charging a deposit.
with cancellations as (
    select
        versions.booking_ref,
        versions.park_id,
        versions.unit_grade,
        versions.nights,
        versions.channel,
        versions.promo_code,
        versions.arrival_date,
        cast(versions.valid_from as date) as cancelled_on,
        date_diff('day', cast(versions.valid_from as date), versions.arrival_date) as days_before,
        previous.total_price_gbp as value_lost_gbp,
        calendar.season_year,
        calendar.season_band
    from {{ ref('int_booking_versions') }} as versions
    inner join {{ ref('int_booking_versions') }} as previous
        on
            versions.booking_ref = previous.booking_ref
            and versions.version_number - 1 = previous.version_number
    inner join {{ ref('dim_date') }} as calendar
        on versions.arrival_date = calendar.stay_date
    where versions.event_type = 'CANCELLED'
),

banded as (
    select
        *,
        case
            when days_before < 0 then 'after arrival'
            when days_before <= 7 then '0-1 weeks'
            when days_before <= 28 then '1-4 weeks'
            when days_before <= 84 then '4-12 weeks'
            else 'over 12 weeks'
        end as notice_band,
        case
            when days_before < 0 then 9
            when days_before <= 7 then 1
            when days_before <= 28 then 2
            when days_before <= 84 then 3
            else 4
        end as notice_rank
    from cancellations
)

select
    season_year,
    notice_band,
    notice_rank,
    park_id,
    season_band,
    count(*) as cancellations,
    sum(nights) as nights_released,
    round(sum(value_lost_gbp), 2) as value_released_gbp,
    round(avg(days_before), 1) as avg_days_notice
from banded
group by season_year, notice_band, notice_rank, park_id, season_band

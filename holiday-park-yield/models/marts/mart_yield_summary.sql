-- The governed numbers: one model that answers park, month, grade and group questions together.
--
-- `grouping sets` rather than four models or four dashboard queries, so that every level is
-- computed from the same rows by the same expressions. A park total that does not agree with the
-- sum of its months is the usual way a dashboard loses an audience, and this makes it impossible.
with nightly as (
    select
        occupancy.park_id,
        parks.park_name,
        occupancy.unit_grade,
        occupancy.season_year,
        calendar.month_key,
        calendar.month_label,
        occupancy.season_band,
        occupancy.units_available,
        occupancy.units_occupied,
        occupancy.units_overbooked,
        occupancy.revenue_gbp,
        occupancy.list_gbp,
        occupancy.guests
    from {{ ref('fct_occupancy_night') }} as occupancy
    inner join {{ ref('dim_date') }} as calendar
        on
            occupancy.stay_date = calendar.stay_date
            and occupancy.season_year = calendar.season_year
    inner join {{ ref('dim_park') }} as parks
        on
            occupancy.park_id = parks.park_id
            and occupancy.season_year = parks.season_year
),

stays as (
    select
        park_id,
        unit_grade,
        season_year,
        strftime(arrival_date, '%Y-%m') as month_key,
        count(*) as bookings,
        count(*) filter (where is_cancelled) as cancellations,
        count(*) filter (where has_promo and not is_cancelled) as promo_bookings,
        sum(nights) filter (where not is_cancelled) as booked_nights,
        avg(nights) filter (where not is_cancelled) as avg_nights,
        avg(booking_lead_days) filter (where not is_cancelled) as avg_lead_days
    from {{ ref('fct_booking') }}
    group by park_id, unit_grade, season_year, strftime(arrival_date, '%Y-%m')
),

combined as (
    select
        nightly.park_id,
        nightly.park_name,
        nightly.unit_grade,
        nightly.season_year,
        nightly.month_key,
        nightly.month_label,
        nightly.units_available,
        nightly.units_occupied,
        nightly.units_overbooked,
        nightly.revenue_gbp,
        nightly.list_gbp,
        nightly.guests,
        cast(0 as bigint) as bookings,
        cast(0 as bigint) as cancellations,
        cast(0 as bigint) as promo_bookings,
        cast(0 as double) as nights_weighted,
        cast(0 as double) as lead_weighted,
        cast(0 as bigint) as active_bookings
    from nightly
    union all
    select
        stays.park_id,
        null as park_name,
        stays.unit_grade,
        stays.season_year,
        stays.month_key,
        null as month_label,
        0 as units_available,
        0 as units_occupied,
        0 as units_overbooked,
        0 as revenue_gbp,
        0 as list_gbp,
        0 as guests,
        stays.bookings,
        stays.cancellations,
        stays.promo_bookings,
        coalesce(stays.avg_nights, 0) * coalesce(stays.bookings - stays.cancellations, 0)
            as nights_weighted,
        coalesce(stays.avg_lead_days, 0) * coalesce(stays.bookings - stays.cancellations, 0)
            as lead_weighted,
        stays.bookings - stays.cancellations as active_bookings
    from stays
)

select
    coalesce(cast(park_id as varchar), 'all parks') as park_key,
    coalesce(max(park_name), 'All parks') as park_name,
    coalesce(unit_grade, 'all grades') as grade_key,
    season_year,
    coalesce(month_key, 'season') as month_key,
    grouping(park_id) as is_all_parks,
    grouping(unit_grade) as is_all_grades,
    grouping(month_key) as is_whole_season,
    sum(units_available) as available_unit_nights,
    sum(units_occupied) as occupied_unit_nights,
    sum(units_overbooked) as overbooked_unit_nights,
    round(100.0 * sum(units_occupied) / nullif(sum(units_available), 0), 2) as occupancy_pct,
    round(sum(revenue_gbp), 2) as revenue_gbp,
    round(sum(revenue_gbp) / nullif(sum(units_occupied), 0), 2) as adr_gbp,
    round(sum(revenue_gbp) / nullif(sum(units_available), 0), 2) as revpan_gbp,
    round(
        100.0 * (sum(list_gbp) - sum(revenue_gbp)) / nullif(sum(list_gbp), 0), 2
    ) as discount_pct,
    sum(bookings) as bookings,
    sum(cancellations) as cancellations,
    round(100.0 * sum(cancellations) / nullif(sum(bookings), 0), 2) as cancellation_rate_pct,
    round(100.0 * sum(promo_bookings) / nullif(sum(active_bookings), 0), 2) as promo_share_pct,
    round(sum(nights_weighted) / nullif(sum(active_bookings), 0), 2) as avg_length_of_stay,
    round(sum(lead_weighted) / nullif(sum(active_bookings), 0), 1) as avg_lead_days
from combined
group by grouping sets (  -- noqa: PRS
    (season_year, park_id, unit_grade, month_key),
    (season_year, park_id, month_key),
    (season_year, park_id, unit_grade),
    (season_year, park_id),
    (season_year, unit_grade),
    (season_year, month_key),
    (season_year)
)

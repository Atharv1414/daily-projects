-- Booking pace: what was on the books for each trading week, every week on the way to it.
--
-- This is the question the revenue meeting actually asks — "are we ahead of last year?" — and it
-- cannot be answered from a table of bookings, because a booking's row says nothing about when
-- it was taken, amended or cancelled. It is answered from the version history: a booking counts
-- towards a snapshot if the version live at that moment was on the books.
with weeks as (
    select distinct
        park_id,
        season_year,
        trading_week_start
    from {{ ref('int_unit_nights') }}
),

spine as (
    select
        weeks.park_id,
        weeks.season_year,
        weeks.trading_week_start,
        cast(horizon.weeks_out as integer) as weeks_out,
        cast(weeks.trading_week_start as timestamp)
        - cast(horizon.weeks_out as integer) * interval 7 day as snapshot_at
    from weeks
    cross join (select unnest(generate_series(0, 26)) as weeks_out) as horizon
),

versions as (
    select
        booking_versions.booking_ref,
        booking_versions.park_id,
        booking_versions.nights,
        booking_versions.total_price_gbp,
        booking_versions.valid_from,
        booking_versions.valid_to,
        calendar.trading_week_start as stay_week_start,
        calendar.season_year
    from {{ ref('int_booking_versions') }} as booking_versions
    inner join {{ ref('dim_date') }} as calendar
        on booking_versions.arrival_date = calendar.stay_date
    where booking_versions.is_on_the_books
),

positions as (
    select
        spine.park_id,
        spine.season_year,
        spine.trading_week_start,
        spine.weeks_out,
        spine.snapshot_at,
        count(versions.booking_ref) as bookings_on_books,
        coalesce(sum(versions.nights), 0) as nights_on_books,
        coalesce(sum(versions.total_price_gbp), 0) as revenue_on_books
    from spine
    left join versions
        on
            spine.park_id = versions.park_id
            and spine.trading_week_start = versions.stay_week_start
            and spine.season_year = versions.season_year
            and spine.snapshot_at >= versions.valid_from
            and spine.snapshot_at < versions.valid_to
    group by
        spine.park_id,
        spine.season_year,
        spine.trading_week_start,
        spine.weeks_out,
        spine.snapshot_at
),

with_final as (
    select
        *,
        max(nights_on_books) filter (where weeks_out = 0) over (
            partition by park_id, season_year, trading_week_start
        ) as final_nights,
        max(revenue_on_books) filter (where weeks_out = 0) over (
            partition by park_id, season_year, trading_week_start
        ) as final_revenue_gbp
    from positions
)

select
    with_final.park_id,
    with_final.season_year,
    with_final.trading_week_start,
    with_final.weeks_out,
    with_final.snapshot_at,
    with_final.bookings_on_books,
    with_final.nights_on_books,
    round(with_final.revenue_on_books, 2) as revenue_on_books,
    with_final.final_nights,
    round(with_final.final_revenue_gbp, 2) as final_revenue_gbp,
    round(
        100.0 * with_final.nights_on_books / nullif(with_final.final_nights, 0), 1
    ) as pct_of_final_nights,
    round(
        100.0 * with_final.revenue_on_books / nullif(with_final.final_revenue_gbp, 0), 1
    ) as pct_of_final_revenue,
    -- The same week of the season a year earlier, 52 weeks back to the day.
    last_year.nights_on_books as nights_on_books_stly,
    round(last_year.revenue_on_books, 2) as revenue_on_books_stly,
    round(
        100.0 * with_final.revenue_on_books / nullif(last_year.revenue_on_books, 0) - 100, 1
    ) as revenue_vs_stly_pct
from with_final
left join positions as last_year
    on
        with_final.park_id = last_year.park_id
        and with_final.weeks_out = last_year.weeks_out
        and with_final.trading_week_start - 364 = last_year.trading_week_start
